"""Plot-level margin simulator and a greedy staggered-calendar optimiser.

Decision framing
----------------
We do not try to predict *the* price. We choose a planting calendar (plot ->
sequence of (crop, planting date)) over a 12-month horizon and evaluate it
against a distribution of possible harvest prices.

Price models (one per crop, ``price_source`` in crops.yaml)
-----------------------------------------------------------
* ``agmarknet`` (empirical bootstrap). For every crop x candidate planting date we
  compute the harvest-window median mandi price in each historical year (see
  harvest_dist). A bootstrap draw picks ONE historical year and applies it to every
  planting in the calendar, which preserves cross-crop correlation within a year (a
  bad onion year hits all onion plots at once). Missing years for a crop/date are
  filled with that crop/date's median across available years. Multi-year crops use
  the median price over their ``harvest_months`` in each calendar year; harvest k of
  a planting uses historical year (drawn year + k), i.e. a block bootstrap that keeps
  the year-to-year sequence.
* ``manual_annual``: data/manual/<crop>.csv. Each (crop, harvest year) in a draw
  gets one year sampled from the sparse annual series times log-normal jitter
  (``manual_jitter_sigma``, mean-preserving). Plantings of the same crop harvesting
  in the same calendar year share the draw.
* ``scenario``: each (crop, harvest year) in a draw samples one row of the
  ``scenarios`` table (price and yield multiplier).

Per planting, per draw (sub-annual):
    margin = acres * (yield_units * noise * yield_mult * price * farmgate_discount - cost_per_acre)
Multi-year crops: establishment cost at planting, recurring cost at the start of
each year of life, and one harvest per year from ``years_to_first_harvest`` (scaled
by ``yield_ramp``) until ``crop_life_years``. Each harvest gets independent
lognormal yield noise (``yield_cv``).

Metrics: expected total margin (full life of every planting, including multi-year
ones), p10 (a 1-in-10 bad year), probability of a loss, the max drawdown of the
cumulative cash curve (costs booked on the planting date, revenue at the middle of
each harvest window) - roughly the working capital at risk - plus, when multi-year
crops are present, an annual-equivalent margin (multi-year life margin / life).

Optimiser (greedy + random restarts)
------------------------------------
Plots are filled in time order: whichever plot becomes free earliest picks the
feasible (crop, planting week) with the best *risk-adjusted margin per
occupied day*:

    score = (mean - risk_aversion * (mean - p10)) / (wait + occupied_days + turnaround)

(occupied_days = crop_life_years x 365 for multi-year crops). Feasible means: crop
allows the plot's soil; planting month allowed; the crop's share of land-time
within the horizon stays under ``max_share``; same-crop plantings on different dates
are at least ``min_gap_days`` apart (up to ``max_plots_per_batch`` plots may share one
date); planted-plus-harvesting acres in every 14-day window stay under
``labour_cap_acres``; and multi-year crops (only offered with
``include_multi_year``) stay under ``max_multi_year_share`` of total acreage.
Labour load of a planting: its full acreage on the planting day; for single-harvest
crops its full acreage on the harvest day; for multi-picking (and multi-year) crops
the acreage spread evenly over the picking span (acres / max(span, 14) per day). If
nothing feasible has a positive score the plot stays fallow for a week. Restarts
perturb scores and plot order; the kept plan is the highest expected margin among
plans whose p10 >= ``min_p10`` (else the highest p10).
"""

from __future__ import annotations

import heapq
import json
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from farm.analysis.common import crop_prices  # noqa: E402
from farm.analysis.harvest_dist import (  # noqa: E402
    MIN_OBS_PER_WINDOW, SeriesWindowMedian, daily_series, harvest_window, safe_date,
)
from farm.config import Crop, CropConfig, Market, Plot  # noqa: E402

LABOUR_WINDOW_DAYS = 14
MIN_YEARS = 3
OPTION_SAMPLES = 1000   # draws used to score manual/scenario/multi-year options


@dataclass
class SimParams:
    start: date
    horizon_days: int = 365
    slot_step_days: int = 7
    max_share: float = 0.40
    min_gap_days: int = 14
    max_plots_per_batch: int = 2
    labour_cap_acres: float = 3.0
    max_wait_days: int = 60
    risk_aversion: float = 0.5
    min_p10: float = 0.0
    restarts: int = 30
    n_draws: int = 4000
    yield_cv: float = 0.15
    seed: int = 7
    include_multi_year: bool = False
    max_multi_year_share: float | None = None   # None -> crops.yaml defaults.max_multi_year_share
    price_method: str = "empirical"   # empirical | forecast | blend (see farm.forecast.integrate)


@dataclass
class Option:
    """A crop planted on a given slot date, with its margin per acre across draws/years."""

    crop: str
    plant: date
    harvest_from: date
    harvest_to: date               # sub-annual: last harvest; multi-year: end of life
    price_by_year: np.ndarray      # agmarknet sub-annual: Rs/quintal per PriceBook year
    margin_per_acre: np.ndarray    # Rs/acre per historical year (or per sampled draw)
    mean: float
    p10: float
    n_real_years: int
    multi_year: bool = False


@dataclass
class Assignment:
    plot: str
    soil: str
    acres: float
    crop: str
    plant: date
    harvest_from: date
    harvest_to: date
    exp_margin: float
    p10_margin: float
    multi_year: bool = False


@dataclass
class PlanResult:
    assignments: list[Assignment]
    metrics: dict
    params: dict
    years: list[int]
    labour: np.ndarray = field(repr=False, default_factory=lambda: np.zeros(0))
    plots: list[tuple[str, str]] = field(default_factory=list)  # (id, soil), incl. fallow plots

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame([asdict(a) for a in self.assignments])


# --------------------------------------------------------------------------
# Prices
# --------------------------------------------------------------------------


def annual_prices(s: pd.Series, years: list[int], months: list[int]) -> np.ndarray:
    """Median of a daily series over ``months`` (all if empty) in each year; NaN if sparse."""
    out = np.full(len(years), np.nan)
    if s.empty:
        return out
    idx = s.index
    sel = s if not months else s[idx.month.isin(months)]
    g = sel.groupby(sel.index.year)
    med = g.median()
    cnt = g.size()
    for i, y in enumerate(years):
        if y in med.index and cnt[y] >= MIN_OBS_PER_WINDOW:
            out[i] = float(med[y])
    return out


class PriceBook:
    """Historical mandi prices per crop (agmarknet crops) plus the manual/scenario tables.

    ``method`` / ``forecast``: with ``blend`` or ``forecast`` and a
    :class:`farm.forecast.integrate.ForecastSource`, agmarknet sub-annual plantings whose
    harvest month is inside the backtested horizon also get forecast prices, rank-mapped
    onto the historical years (see :meth:`forecast_prices`). ``forecast_usage`` records,
    per crop, how many plantings used the forecast and why the others did not.
    Price floors (crop.price_floor, e.g. paddy MSP) are applied to every price.
    """

    def __init__(self, df: pd.DataFrame, cfg: CropConfig, markets: list[Market],
                 crops: dict[str, Crop] | None = None, method: str = "empirical",
                 forecast=None) -> None:
        self.cfg = cfg
        self.method = method
        self.forecast = forecast if method != "empirical" else None
        self.forecast_usage: dict[str, dict[str, int]] = {}
        self.crops = crops if crops is not None else cfg.enabled()
        self.series: dict[str, SeriesWindowMedian] = {}
        self.raw: dict[str, pd.Series] = {}
        years: set[int] = set()
        for key, crop in self.crops.items():
            if crop.price_source != "agmarknet":
                continue
            s = daily_series(crop_prices(df, crop, markets))
            self.raw[key] = s
            wm = SeriesWindowMedian(s)
            self.series[key] = wm
            years.update(wm.years())
        self.years = sorted(years) or [0]
        self._cache: dict[tuple, tuple[np.ndarray, int]] = {}

    @property
    def n_years(self) -> int:
        return len(self.years)

    def prices(self, crop: Crop, month: int, day: int, year: int | None = None) -> tuple[np.ndarray, int]:
        """Agmarknet sub-annual: (harvest-window price over self.years, NaNs filled; n real years),
        floored at the crop's price floor for a planting in ``year`` (latest floor if None).
        A crop with a floor but no mandi rows is priced AT the floor (n = floor years)."""
        k = ("w", crop.key, month, day, year if crop.has_floor else None)
        if k not in self._cache:
            wm = self.series.get(crop.key)
            pad = self.cfg.harvest_window_pad_days
            v = np.full(len(self.years), np.nan)
            if wm is not None:
                for i, y in enumerate(self.years):
                    s, e = harvest_window(safe_date(y, month, day), crop, pad)
                    v[i] = wm.median(s, e)
            v, n = _fill(v)
            if crop.has_floor:
                when = None
                if year is not None:
                    s, e = harvest_window(safe_date(year, month, day), crop, pad)
                    when = s + (e - s) / 2
                if n == 0:
                    v, n = np.full(len(self.years), crop.floor_for(when)), len(crop.price_floor)
                else:
                    v = crop.apply_floor(v, when)
            self._cache[k] = (v, n)
        return self._cache[k]

    def forecast_prices(self, crop: Crop, plant: date) -> np.ndarray | None:
        """Forecast harvest prices over self.years (rank-mapped onto the empirical years),
        or None when the forecast does not apply (method empirical, multi-year or
        non-mandi crop, harvest beyond the tested horizon, climatology selected)."""
        if self.forecast is None or crop.multi_year or crop.price_source != "agmarknet":
            return None
        k = ("f", crop.key, plant)
        if k not in self._cache:
            from farm.forecast.integrate import harvest_mid, rank_mapped
            hs, he = harvest_window(plant, crop, self.cfg.harvest_window_pad_days)
            mid = harvest_mid(hs, he)
            pick = self.forecast.pick(crop.key, mid)
            u = self.forecast_usage.setdefault(crop.key, {})
            lab = "forecast used" if pick.use else pick.reason.split(":")[0]
            u[lab] = u.get(lab, 0) + 1
            v, n = self.prices(crop, plant.month, plant.day, plant.year)
            out = None
            if pick.use and n:
                out = crop.apply_floor(rank_mapped(v, pick), mid)
            self._cache[k] = out
        return self._cache[k]

    def annual(self, crop: Crop) -> tuple[np.ndarray, int]:
        """Agmarknet multi-year: (median over harvest_months per year, NaNs filled; n real)."""
        k = ("a", crop.key)
        if k not in self._cache:
            v = annual_prices(self.raw.get(crop.key, pd.Series(dtype=float)), self.years,
                              crop.harvest_months)
            v, n = _fill(v)
            self._cache[k] = (crop.apply_floor(v) if n else v, n)
        return self._cache[k]

    def evidence(self, crop: Crop, plant: date) -> int:
        """Number of independent price observations behind this crop's price model."""
        if crop.price_source == "agmarknet":
            return (self.annual(crop) if crop.multi_year
                    else self.prices(crop, plant.month, plant.day, plant.year))[1]
        if crop.price_source == "manual_annual":
            return len(crop.manual_prices)
        return 10 ** 6  # scenario: a fully specified distribution


def _fill(v: np.ndarray) -> tuple[np.ndarray, int]:
    n = int(np.isfinite(v).sum())
    if n:
        v = v.copy()
        v[~np.isfinite(v)] = np.nanmedian(v)
    return v, n


class DrawContext:
    """Shared randomness for one bootstrap: historical-year index per draw plus cached
    manual/scenario draws per (crop, harvest calendar year)."""

    def __init__(self, book: PriceBook, n: int, rng: np.random.Generator,
                 ydraw: np.ndarray | None = None, world: np.ndarray | None = None) -> None:
        self.book = book
        self.n = n
        self.rng = rng
        self.ydraw = ydraw if ydraw is not None else rng.integers(0, book.n_years, n)
        # blend: per draw, "forecast world" (True) or "history world" (False), shared by every
        # crop in the draw; from its own RNG so the main stream is unchanged.
        self.world = world if world is not None else np.random.default_rng(987_654 + n).random(n) < 0.5
        self._cache: dict[tuple[str, int], tuple[np.ndarray, np.ndarray]] = {}

    def prices(self, crop: Crop, plant: date, k: int, offset_years: float) -> tuple[np.ndarray, np.ndarray]:
        """(price per draw in Rs per price unit, yield multiplier per draw) for harvest k."""
        ones = np.ones(self.n)
        if crop.price_source == "agmarknet":
            if crop.multi_year:
                v, _ = self.book.annual(crop)
                return v[(self.ydraw + k) % len(v)], ones
            v, _ = self.book.prices(crop, plant.month, plant.day, plant.year)
            fc = self.book.forecast_prices(crop, plant)
            if fc is None:
                return v[self.ydraw], ones
            if self.book.method == "forecast":
                return fc[self.ydraw], ones
            return np.where(self.world, fc[self.ydraw], v[self.ydraw]), ones
        hdate = plant + timedelta(days=int(round(offset_years * 365)))
        hy = hdate.year
        key = (crop.key, hy)
        if key not in self._cache:
            if crop.price_source == "manual_annual":
                vals = np.array(list(crop.manual_prices.values()), dtype=float)
                base = vals[self.rng.integers(0, len(vals), self.n)]
                s = crop.manual_jitter_sigma
                jit = self.rng.lognormal(-s * s / 2, s, self.n) if s > 0 else ones
                self._cache[key] = (crop.apply_floor(base * jit, hdate), ones)
            else:  # scenario
                probs = np.array([sc.probability for sc in crop.scenarios])
                idx = self.rng.choice(len(probs), size=self.n, p=probs / probs.sum())
                price = crop.apply_floor(np.array([sc.price for sc in crop.scenarios])[idx], hdate)
                ym = np.array([sc.yield_multiplier for sc in crop.scenarios])[idx]
                self._cache[key] = (price, ym)
        return self._cache[key]


def planting_cashflows(
    crop: Crop, plant: date, ctx: DrawContext, irrigation: str,
    rng: np.random.Generator | None = None, yield_cv: float = 0.0,
) -> list[tuple[int, np.ndarray]]:
    """Per-acre cash events [(days after planting, Rs per draw)] for one planting."""
    n = ctx.n
    sigma = np.sqrt(np.log(1 + yield_cv ** 2)) if yield_cv > 0 else 0.0

    def noise() -> np.ndarray:
        if sigma and rng is not None:
            return rng.lognormal(-sigma ** 2 / 2, sigma, n)
        return np.ones(n)

    q = crop.yield_units(irrigation) * crop.farmgate_discount
    events: list[tuple[int, np.ndarray]] = []
    if not crop.multi_year:
        price, ym = ctx.prices(crop, plant, 0, crop.duration_days / 365)
        events.append((0, np.full(n, -crop.total_cost_per_acre)))
        t_rev = crop.duration_days - crop.harvest_span_days // 2
        events.append((t_rev, q * price * ym * noise()))
        return events
    events.append((0, np.full(n, -crop.establishment_cost)))
    for yr, frac in crop.recurring_schedule():
        events.append((int(round(yr * 365)), np.full(n, -crop.total_cost_per_acre * frac)))
    for k, off in enumerate(crop.harvest_offsets_years()):
        price, ym = ctx.prices(crop, plant, k, off)
        t = int(round(off * 365)) + crop.harvest_span_days // 2
        events.append((t, q * crop.ramp(k) * price * ym * noise()))
    return events


def margin_samples(crop: Crop, plant: date, ctx: DrawContext, irrigation: str) -> np.ndarray:
    return np.sum([e[1] for e in planting_cashflows(crop, plant, ctx, irrigation)], axis=0)


def occupancy(crop: Crop, plant: date) -> tuple[date, date]:
    """(first harvest, plot released) - the harvest window for sub-annual crops."""
    if not crop.multi_year:
        return harvest_window(plant, crop, 0)
    first = plant + timedelta(days=int(round(crop.years_to_first_harvest * 365)))
    return first, plant + timedelta(days=crop.occupancy_days)


def make_option(book: PriceBook, crop: Crop, plant: date, irrigation: str, seed: int) -> Option:
    hf, ht = occupancy(crop, plant)
    n_real = book.evidence(crop, plant)
    if crop.price_source == "agmarknet" and not crop.multi_year:
        price, n_real = book.prices(crop, plant.month, plant.day, plant.year)
        ny = book.n_years
        fc = book.forecast_prices(crop, plant)
        if fc is not None and book.method == "blend":   # every year in both worlds, 50/50
            ctx = DrawContext(book, 2 * ny, np.random.default_rng(seed),
                              ydraw=np.concatenate([np.arange(ny), np.arange(ny)]),
                              world=np.repeat([False, True], ny))
        else:
            ctx = DrawContext(book, ny, np.random.default_rng(seed), ydraw=np.arange(ny),
                              world=np.ones(ny, dtype=bool))
    else:
        price = np.zeros(0)
        ctx = DrawContext(book, OPTION_SAMPLES, np.random.default_rng(seed))
    m = margin_samples(crop, plant, ctx, irrigation)
    return Option(crop.key, plant, hf, ht, price, m, float(m.mean()), float(np.percentile(m, 10)),
                  n_real, crop.multi_year)


def build_options(book: PriceBook, cfg: CropConfig, p: SimParams) -> list[Option]:
    """All (crop, weekly slot) options inside the horizon with enough price evidence.

    Sub-annual crops must finish harvesting inside the horizon; multi-year crops only
    need to be planted inside it.
    """
    opts = []
    end = p.start + timedelta(days=p.horizon_days)
    for key, crop in book.crops.items():
        d = p.start
        while d < end:
            if d.month in crop.planting_months:
                _, ht = occupancy(crop, d)
                if crop.multi_year or ht <= end:
                    need = MIN_YEARS if crop.price_source == "agmarknet" else 2
                    if book.evidence(crop, d) >= need:
                        opts.append(make_option(book, crop, d, cfg.irrigation,
                                                p.seed + 31 * len(opts)))
            d += timedelta(days=p.slot_step_days)
    return opts


def scoped_crops(cfg: CropConfig, p: SimParams) -> dict[str, Crop]:
    return cfg.enabled(include_multi_year=p.include_multi_year)


# --------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------


def evaluate(
    assignments: list[Assignment], book: PriceBook, opt_index: dict[tuple[str, date], Option],
    cfg: CropConfig, p: SimParams, rng: np.random.Generator | None = None,
) -> dict:
    """Bootstrap the whole calendar. Same historical year applied to all plantings per draw."""
    rng = rng or np.random.default_rng(p.seed + 1000)
    nd = p.n_draws
    if not assignments:
        return {"expected_margin": 0.0, "p10_margin": 0.0, "p50_margin": 0.0, "p90_margin": 0.0,
                "prob_loss": 0.0, "max_drawdown_mean": 0.0, "max_drawdown_p90": 0.0,
                "peak_working_capital_mean": 0.0, "n_plantings": 0, "planted_acres": 0.0,
                "multi_year_plantings": 0, "multi_year_acres": 0.0,
                "expected_margin_sub_annual": 0.0, "expected_margin_multi_year_life": 0.0,
                "expected_margin_annual_equivalent": 0.0}
    ctx = DrawContext(book, nd, rng)
    events: list[tuple[int, np.ndarray]] = []
    total = np.zeros(nd)
    sub = np.zeros(nd)
    multi = np.zeros(nd)
    multi_annual = np.zeros(nd)
    for a in assignments:
        crop = cfg.crops[a.crop]
        off = (a.plant - p.start).days
        cf = planting_cashflows(crop, a.plant, ctx, cfg.irrigation, rng=rng, yield_cv=p.yield_cv)
        m = np.zeros(nd)
        for t, amt in cf:
            events.append((off + t, a.acres * amt))
            m += a.acres * amt
        total += m
        if crop.multi_year:
            multi += m
            multi_annual += m / max(crop.crop_life_years, 1e-9)
        else:
            sub += m
    events.sort(key=lambda e: e[0])
    cash = np.cumsum(np.vstack([e[1] for e in events]), axis=0)
    runmax = np.maximum.accumulate(np.maximum(cash, 0.0), axis=0)
    dd = (runmax - cash).max(axis=0)
    my = [a for a in assignments if cfg.crops[a.crop].multi_year]
    return {
        "expected_margin": float(total.mean()),
        "p10_margin": float(np.percentile(total, 10)),
        "p50_margin": float(np.percentile(total, 50)),
        "p90_margin": float(np.percentile(total, 90)),
        "prob_loss": float((total < 0).mean()),
        "max_drawdown_mean": float(dd.mean()),
        "max_drawdown_p90": float(np.percentile(dd, 90)),
        "peak_working_capital_mean": float(np.maximum(-cash.min(axis=0), 0).mean()),
        "n_plantings": len(assignments),
        "planted_acres": float(sum(a.acres for a in assignments)),
        "multi_year_plantings": len(my),
        "multi_year_acres": float(sum(a.acres for a in my)),
        "expected_margin_sub_annual": float(sub.mean()),
        "expected_margin_multi_year_life": float(multi.mean()),
        "expected_margin_annual_equivalent": float((sub + multi_annual).mean()),
    }


# --------------------------------------------------------------------------
# Greedy optimiser
# --------------------------------------------------------------------------


def labour_profile(o: Option, start: date, n_days: int) -> tuple[np.ndarray, np.ndarray]:
    """(window-start indices, load per acre) of one planting on the 14-day labour windows.

    Daily load per acre: 1.0 on the planting day; for single-harvest crops 1.0 on
    the harvest day; for picking crops (and multi-year crops) 1/max(span,14) per day
    of the span. Days beyond the horizon are ignored.
    Window load L[t] = sum of daily load over [t, t + 14).
    """
    daily = np.zeros(n_days + LABOUR_WINDOW_DAYS)
    last = len(daily) - 1
    pi = (o.plant - start).days
    hs, he = (o.harvest_from - start).days, (o.harvest_to - start).days
    if 0 <= pi <= last:
        daily[pi] += 1.0
    span = he - hs
    if span <= 0:
        if 0 <= he <= last:
            daily[he] += 1.0
    elif hs <= last:
        daily[max(hs, 0):min(he, last) + 1] += 1.0 / max(span + 1, LABOUR_WINDOW_DAYS)
    csum = np.concatenate([[0.0], np.cumsum(daily)])
    t = np.arange(n_days)
    win = csum[np.minimum(t + LABOUR_WINDOW_DAYS, len(daily))] - csum[t]
    nz = np.nonzero(win > 1e-12)[0]
    return nz, win[nz]


class _State:
    def __init__(self, plots: list[Plot], p: SimParams, cfg: CropConfig,
                 profiles: dict[tuple[str, date], tuple[np.ndarray, np.ndarray]]) -> None:
        self.p = p
        self.cfg = cfg
        self.H = p.horizon_days + 1
        self.end = p.start + timedelta(days=p.horizon_days)
        self.labour = np.zeros(self.H)  # load of the 14-day window starting each day
        self.profiles = profiles
        self.share_used: dict[str, float] = {}
        total_acres = sum(pl.acres for pl in plots)
        self.share_cap = p.max_share * total_acres * p.horizon_days
        my_share = p.max_multi_year_share if p.max_multi_year_share is not None else cfg.max_multi_year_share
        self.multi_cap = my_share * total_acres
        self.multi_used = 0.0
        self.dates_by_crop: dict[str, dict[date, int]] = {}
        self.assignments: list[Assignment] = []

    def _occ(self, plot: Plot, o: Option) -> float:
        return plot.acres * (min(o.harvest_to, self.end) - o.plant).days

    def feasible(self, plot: Plot, o: Option) -> bool:
        crop = self.cfg.crops[o.crop]
        if plot.soil not in crop.soil_ok:
            return False
        if o.multi_year and self.multi_used + plot.acres > self.multi_cap + 1e-9:
            return False
        if self.share_used.get(o.crop, 0.0) + self._occ(plot, o) > self.share_cap:
            return False
        for d, cnt in self.dates_by_crop.get(o.crop, {}).items():
            if d == o.plant:
                if cnt >= self.p.max_plots_per_batch:
                    return False
            elif abs((d - o.plant).days) < self.p.min_gap_days:
                return False
        idx, load = self.profiles[(o.crop, o.plant)]
        if len(idx) and (self.labour[idx] + plot.acres * load).max() > self.p.labour_cap_acres + 1e-9:
            return False
        return True

    def commit(self, plot: Plot, o: Option) -> None:
        idx, load = self.profiles[(o.crop, o.plant)]
        self.labour[idx] += plot.acres * load
        self.share_used[o.crop] = self.share_used.get(o.crop, 0.0) + self._occ(plot, o)
        if o.multi_year:
            self.multi_used += plot.acres
        dd = self.dates_by_crop.setdefault(o.crop, {})
        dd[o.plant] = dd.get(o.plant, 0) + 1
        self.assignments.append(Assignment(
            plot=plot.id, soil=plot.soil, acres=plot.acres, crop=o.crop, plant=o.plant,
            harvest_from=o.harvest_from, harvest_to=o.harvest_to,
            exp_margin=round(o.mean * plot.acres), p10_margin=round(o.p10 * plot.acres),
            multi_year=o.multi_year))


def greedy_plan(
    plots: list[Plot], options: list[Option], cfg: CropConfig, p: SimParams,
    rng: np.random.Generator, noise: float = 0.0,
    profiles: dict[tuple[str, date], tuple[np.ndarray, np.ndarray]] | None = None,
) -> _State:
    if profiles is None:
        profiles = {(o.crop, o.plant): labour_profile(o, p.start, p.horizon_days + 1) for o in options}
    st = _State(plots, p, cfg, profiles)
    end = p.start + timedelta(days=p.horizon_days)
    by_date: dict[date, list[Option]] = {}
    for o in options:
        by_date.setdefault(o.plant, []).append(o)
    slot_dates = sorted(by_date)
    turnaround = cfg.turnaround_days
    order = rng.permutation(len(plots))
    heap = [(p.start, int(r), i) for r, i in zip(range(len(plots)), order)]
    heapq.heapify(heap)
    while heap:
        free, _, i = heapq.heappop(heap)
        if free >= end:
            continue
        plot = plots[i]
        best, best_score = None, 0.0
        for d in slot_dates:
            if d < free:
                continue
            wait = (d - free).days
            if wait > p.max_wait_days:
                break
            for o in by_date[d]:
                ra = o.mean - p.risk_aversion * (o.mean - o.p10)
                if ra <= 0:
                    continue
                score = ra / (wait + (o.harvest_to - o.plant).days + turnaround)
                if noise:
                    score *= 1.0 + noise * rng.standard_normal()
                if score > best_score and st.feasible(plot, o):
                    best, best_score = o, score
        if best is None:
            heapq.heappush(heap, (free + timedelta(days=7), int(rng.integers(1 << 30)), i))
            continue
        st.commit(plot, best)
        heapq.heappush(heap, (best.harvest_to + timedelta(days=turnaround),
                              int(rng.integers(1 << 30)), i))
    return st


def optimise(
    df: pd.DataFrame, cfg: CropConfig, plots: list[Plot], markets: list[Market], p: SimParams,
    forecast=None,
) -> PlanResult:
    """Greedy with random restarts; returns the best plan per the selection rule.
    ``forecast`` (a ForecastSource) is used when ``p.price_method`` is blend/forecast."""
    book = PriceBook(df, cfg, markets, crops=scoped_crops(cfg, p), method=p.price_method,
                     forecast=forecast)
    options = build_options(book, cfg, p)
    if not options:
        raise ValueError("no feasible (crop, planting date) options - is there price data "
                         "for the enabled crops and local markets?")
    idx = {(o.crop, o.plant): o for o in options}
    profiles = {k: labour_profile(o, p.start, p.horizon_days + 1) for k, o in idx.items()}
    rng = np.random.default_rng(p.seed)
    best: tuple[_State, dict] | None = None
    tried = []
    for r in range(max(1, p.restarts)):
        st = greedy_plan(plots, options, cfg, p, rng, noise=0.0 if r == 0 else 0.25,
                         profiles=profiles)
        m = evaluate(st.assignments, book, idx, cfg, p,
                     rng=np.random.default_rng(p.seed + 1000))  # common random numbers
        tried.append(m)
        ok = m["p10_margin"] >= p.min_p10
        if best is None:
            best = (st, m)
            continue
        bok = best[1]["p10_margin"] >= p.min_p10
        if (ok and not bok) or (ok and bok and m["expected_margin"] > best[1]["expected_margin"]) or \
           (not ok and not bok and m["p10_margin"] > best[1]["p10_margin"]):
            best = (st, m)
    st, m = best
    m["restarts"] = len(tried)
    m["restart_expected_range"] = [float(min(t["expected_margin"] for t in tried)),
                                   float(max(t["expected_margin"] for t in tried))]
    m["meets_min_p10"] = m["p10_margin"] >= p.min_p10
    m["crops_considered"] = len(book.crops)
    m["options"] = len(options)
    m["price_method"] = p.price_method
    m["forecast_usage"] = forecast_usage_summary(book, p.price_method, forecast)
    params = {k: (str(v) if isinstance(v, date) else v) for k, v in asdict(p).items()}
    params["irrigation"] = cfg.irrigation
    params["turnaround_days"] = cfg.turnaround_days
    params["max_multi_year_share"] = (p.max_multi_year_share if p.max_multi_year_share is not None
                                      else cfg.max_multi_year_share)
    st.assignments.sort(key=lambda a: (a.plot, a.plant))
    return PlanResult(st.assignments, m, params, book.years, labour=st.labour,
                      plots=[(pl.id, pl.soil) for pl in plots])


def forecast_usage_summary(book: PriceBook, method: str, forecast) -> dict:
    """{"method", "forecast_available", "options_using_forecast", "by_crop": {crop: {reason: n}}}."""
    used = sum(v.get("forecast used", 0) for v in book.forecast_usage.values())
    return {"method": method, "forecast_available": forecast is not None and method != "empirical",
            "options_using_forecast": int(used),
            "options_checked": int(sum(sum(v.values()) for v in book.forecast_usage.values())),
            "by_crop": book.forecast_usage}


def evaluate_calendar(
    df: pd.DataFrame, cfg: CropConfig, plots: list[Plot], markets: list[Market],
    p: SimParams, calendar: pd.DataFrame, return_plan: bool = False, forecast=None,
) -> dict | tuple[dict, pd.DataFrame]:
    """Evaluate a user-supplied calendar (columns: plot, crop, plant [YYYY-MM-DD]).

    Any crop in crops.yaml may appear, including multi-year and disabled ones.
    ``return_plan=True`` also returns the plantings as a frame (same columns as plan.csv).
    """
    used = {str(c): cfg.crops[str(c)] for c in calendar["crop"].unique()}
    book = PriceBook(df, cfg, markets, crops=used, method=p.price_method, forecast=forecast)
    pl = {x.id: x for x in plots}
    idx: dict[tuple[str, date], Option] = {}
    assigns = []
    for row in calendar.itertuples(index=False):
        crop = cfg.crops[row.crop]
        d = pd.Timestamp(row.plant).date()
        o = make_option(book, crop, d, cfg.irrigation, p.seed)
        idx[(crop.key, d)] = o
        plot = pl[str(row.plot)]
        assigns.append(Assignment(plot.id, plot.soil, plot.acres, crop.key, d, o.harvest_from,
                                  o.harvest_to, round(o.mean * plot.acres), round(o.p10 * plot.acres),
                                  crop.multi_year))
    m = evaluate(assigns, book, idx, cfg, p)
    if return_plan:
        return m, pd.DataFrame([asdict(a) for a in assigns])
    return m


# --------------------------------------------------------------------------
# Outputs
# --------------------------------------------------------------------------

INK, INK_2, GRID, BAR, CAP = "#191919", "#666666", "#e6e6e6", "#257de0", "#dc3c3d"


def plot_calendar(res: PlanResult, p: SimParams, out_path: Path, title_note: str = "") -> Path:
    """Gantt of plantings per plot (labelled with crop) and the 14-day labour load."""
    df = res.frame()
    soil = dict(res.plots) or (dict(zip(df["plot"], df["soil"])) if not df.empty else {})
    plots = sorted(soil)
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(13, 0.28 * max(len(plots), 8) + 2.6), sharex=True,
                                  gridspec_kw={"height_ratios": [max(len(plots), 8) * 0.28, 1.6]})
    ypos = {pl: i for i, pl in enumerate(plots)}
    days = len(res.labour)
    for a in df.itertuples(index=False):
        x0 = (a.plant - p.start).days
        x1 = min((a.harvest_to - p.start).days, days)
        hs = min((a.harvest_from - p.start).days, days)
        y = ypos[a.plot]
        multi = bool(getattr(a, "multi_year", False))
        ax.barh(y, x1 - x0, left=x0, height=0.72, color="#b6d5f8", edgecolor="white", linewidth=1,
                hatch="//" if multi else None)
        if hs < days:
            ax.barh(y, max(x1 - hs, 3), left=hs, height=0.72, color=BAR, edgecolor="white", linewidth=1)
        label = a.crop.replace("_", " ") + (" (multi-year)" if multi else "")
        ax.text(x0 + 2, y, label, va="center", ha="left", fontsize=6.5, color=INK)
    ax.set_yticks(range(len(plots)))
    ax.set_yticklabels([f"{pl} ({soil[pl]})" for pl in plots], fontsize=7, color=INK_2)
    ax.invert_yaxis()
    ax.set_title("Planting calendar (light = growing, dark = harvest window)"
                 + (f"   |   {title_note}" if title_note else ""), fontsize=10, color=INK, loc="left")
    ax.set_xlim(0, days)
    ax2.plot(np.arange(days), res.labour, color=BAR, linewidth=2)
    ax2.axhline(p.labour_cap_acres, color=CAP, linewidth=1, linestyle=(0, (3, 2)))
    ax2.text(days, p.labour_cap_acres, " cap", color=INK_2, fontsize=7, va="center")
    ax2.set_ylabel("acres in\n14-day window", fontsize=7, color=INK_2)
    ticks = [d for d in range(0, days, 1) if (p.start + timedelta(days=d)).day == 1]
    ax2.set_xticks(ticks)
    ax2.set_xticklabels([(p.start + timedelta(days=d)).strftime("%b %Y") for d in ticks], fontsize=7, color=INK_2)
    for a_ in (ax, ax2):
        a_.grid(axis="x", color=GRID, linewidth=0.6)
        for s in ("top", "right"):
            a_.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            a_.spines[s].set_color(GRID)
        a_.tick_params(colors=INK_2, labelsize=7)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=130)
    plt.close(fig)
    return out_path


def save_result(res: PlanResult, out_dir: Path, is_synthetic: bool) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    csv = out_dir / "plan.csv"
    res.frame().to_csv(csv, index=False)
    js = out_dir / "plan_summary.json"
    js.write_text(json.dumps({"synthetic_data": is_synthetic, "metrics": res.metrics,
                              "params": res.params, "price_years": res.years}, indent=2, default=str))
    return {"csv": csv, "json": js}
