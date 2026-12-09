"""Plot-level margin simulator and a greedy staggered-calendar optimiser.

Decision framing
----------------
We do not try to predict *the* price. We choose a planting calendar (plot ->
sequence of (crop, planting date)) over a 12-month horizon and evaluate it
against the empirical distribution of harvest-window prices from past years.

Price model (bootstrap)
-----------------------
For every crop x candidate planting date we compute the harvest-window median
mandi price in each historical year (see harvest_dist). A bootstrap draw picks
ONE historical year and applies it to every planting in the calendar, which
preserves cross-crop correlation within a year (a bad onion year hits all onion
plots at once). Each planting also gets independent multiplicative yield noise
(lognormal, ``yield_cv``). Missing years for a crop/date are filled with that
crop/date's median across available years.

Per planting, per draw:
    margin = acres * (yield_t * 10 * noise * price_rs_per_quintal * farmgate_discount - cost_per_acre)

Metrics: expected total margin, p10 (a 1-in-10 bad year), probability of a
loss, and the max drawdown of the cumulative cash curve (costs booked on the
planting date, revenue at the middle of the harvest window) - roughly the
working capital at risk.

Optimiser (greedy + random restarts)
------------------------------------
Plots are filled in time order: whichever plot becomes free earliest picks the
feasible (crop, planting week) with the best *risk-adjusted margin per
occupied day*:

    score = (mean - risk_aversion * (mean - p10)) / (wait + duration + turnaround)

Feasible means: crop allows the plot's soil; planting month allowed; the crop's
share of land-time stays under ``max_share``; same-crop plantings on different
dates are at least ``min_gap_days`` apart (up to ``max_plots_per_batch`` plots
may share one date); and planted-plus-harvesting acres in every 14-day window
stay under ``labour_cap_acres``. Labour load of a planting: its full
acreage on the planting day; for single-harvest crops its full acreage on the
harvest day; for multi-picking crops the acreage spread evenly over the picking
span (acres / max(span, 14) per day), so a 0.3-acre brinjal plot picked over
100 days loads each 14-day window with ~0.04 acres rather than 0.3. If nothing feasible has a positive score the
plot stays fallow for a week. Restarts perturb scores and plot order; the
kept plan is the highest expected margin among plans whose p10 >= ``min_p10``
(else the highest p10).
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
    SeriesWindowMedian, daily_series, harvest_window, safe_date,
)
from farm.config import Crop, CropConfig, Market, Plot  # noqa: E402

LABOUR_WINDOW_DAYS = 14
MIN_YEARS = 3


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


@dataclass
class Option:
    """A crop planted on a given slot date, with its per-year margin per acre."""

    crop: str
    plant: date
    harvest_from: date
    harvest_to: date
    price_by_year: np.ndarray      # Rs/quintal, aligned to PriceBook.years
    margin_per_acre: np.ndarray    # Rs/acre per historical year
    mean: float
    p10: float
    n_real_years: int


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


class PriceBook:
    """Per crop x planting date: harvest-window price in each historical year."""

    def __init__(self, df: pd.DataFrame, cfg: CropConfig, markets: list[Market]) -> None:
        self.cfg = cfg
        self.series: dict[str, SeriesWindowMedian] = {}
        years: set[int] = set()
        for key, crop in cfg.enabled().items():
            wm = SeriesWindowMedian(daily_series(crop_prices(df, crop, markets)))
            self.series[key] = wm
            years.update(wm.years())
        self.years = sorted(years)
        self._cache: dict[tuple[str, int, int], tuple[np.ndarray, int]] = {}

    def prices(self, crop: Crop, month: int, day: int) -> tuple[np.ndarray, int]:
        """(price vector over self.years with NaNs filled, number of real years)."""
        k = (crop.key, month, day)
        if k not in self._cache:
            wm = self.series[crop.key]
            pad = self.cfg.harvest_window_pad_days
            v = np.full(len(self.years), np.nan)
            for i, y in enumerate(self.years):
                s, e = harvest_window(safe_date(y, month, day), crop, pad)
                v[i] = wm.median(s, e)
            n = int(np.isfinite(v).sum())
            if n:
                v[~np.isfinite(v)] = np.nanmedian(v)
            self._cache[k] = (v, n)
        return self._cache[k]


def build_options(book: PriceBook, cfg: CropConfig, p: SimParams) -> list[Option]:
    """All (crop, weekly slot) options inside the horizon with >= MIN_YEARS of evidence."""
    opts = []
    end = p.start + timedelta(days=p.horizon_days)
    irr = cfg.irrigation
    for key, crop in cfg.enabled().items():
        d = p.start
        while d < end:
            if d.month in crop.planting_months:
                hf, ht = harvest_window(d, crop, 0)
                if ht <= end:
                    price, n = book.prices(crop, d.month, d.day)
                    if n >= MIN_YEARS:
                        rev = crop.yield_t(irr) * 10.0 * price * crop.farmgate_discount
                        m = rev - crop.total_cost_per_acre
                        opts.append(Option(key, d, hf, ht, price, m, float(m.mean()),
                                           float(np.percentile(m, 10)), n))
            d += timedelta(days=p.slot_step_days)
    return opts


# --------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------


def evaluate(
    assignments: list[Assignment], book_years: list[int], opt_index: dict[tuple[str, date], Option],
    cfg: CropConfig, p: SimParams, rng: np.random.Generator | None = None,
) -> dict:
    """Bootstrap the whole calendar. Same historical year applied to all plantings per draw."""
    rng = rng or np.random.default_rng(p.seed + 1000)
    nd = p.n_draws
    if not assignments:
        return {"expected_margin": 0.0, "p10_margin": 0.0, "p50_margin": 0.0, "p90_margin": 0.0,
                "prob_loss": 0.0, "max_drawdown_mean": 0.0, "max_drawdown_p90": 0.0,
                "peak_working_capital_mean": 0.0, "n_plantings": 0, "planted_acres": 0.0}
    ny = len(book_years)
    ydraw = rng.integers(0, ny, nd)
    sigma = np.sqrt(np.log(1 + p.yield_cv ** 2))
    events: list[tuple[int, np.ndarray]] = []
    total = np.zeros(nd)
    for a in assignments:
        o = opt_index[(a.crop, a.plant)]
        crop = cfg.crops[a.crop]
        noise = rng.lognormal(-sigma ** 2 / 2, sigma, nd)
        rev = a.acres * crop.yield_t(cfg.irrigation) * 10 * crop.farmgate_discount * o.price_by_year[ydraw] * noise
        cost = a.acres * crop.total_cost_per_acre
        total += rev - cost
        t_cost = (a.plant - p.start).days
        t_rev = (a.harvest_from - p.start).days + (a.harvest_to - a.harvest_from).days // 2
        events.append((t_cost, np.full(nd, -cost)))
        events.append((t_rev, rev))
    events.sort(key=lambda e: e[0])
    cash = np.cumsum(np.vstack([e[1] for e in events]), axis=0)
    runmax = np.maximum.accumulate(np.maximum(cash, 0.0), axis=0)
    dd = (runmax - cash).max(axis=0)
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
    }


# --------------------------------------------------------------------------
# Greedy optimiser
# --------------------------------------------------------------------------


def labour_profile(o: Option, start: date, n_days: int) -> tuple[np.ndarray, np.ndarray]:
    """(window-start indices, load per acre) of one planting on the 14-day labour windows.

    Daily load per acre: 1.0 on the planting day; for single-harvest crops 1.0 on
    the harvest day; for picking crops 1/max(span,14) per day of the span.
    Window load L[t] = sum of daily load over [t, t + 14).
    """
    daily = np.zeros(n_days + LABOUR_WINDOW_DAYS)
    pi = (o.plant - start).days
    hs, he = (o.harvest_from - start).days, (o.harvest_to - start).days
    daily[pi] += 1.0
    span = he - hs
    if span <= 0:
        daily[he] += 1.0
    else:
        daily[hs:he + 1] += 1.0 / max(span + 1, LABOUR_WINDOW_DAYS)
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
        self.labour = np.zeros(self.H)  # load of the 14-day window starting each day
        self.profiles = profiles
        self.share_used: dict[str, float] = {}
        self.share_cap = p.max_share * sum(pl.acres for pl in plots) * p.horizon_days
        self.dates_by_crop: dict[str, dict[date, int]] = {}
        self.assignments: list[Assignment] = []

    def feasible(self, plot: Plot, o: Option) -> bool:
        crop = self.cfg.crops[o.crop]
        if plot.soil not in crop.soil_ok:
            return False
        occ = plot.acres * (o.harvest_to - o.plant).days
        if self.share_used.get(o.crop, 0.0) + occ > self.share_cap:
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
        self.share_used[o.crop] = self.share_used.get(o.crop, 0.0) + plot.acres * (o.harvest_to - o.plant).days
        dd = self.dates_by_crop.setdefault(o.crop, {})
        dd[o.plant] = dd.get(o.plant, 0) + 1
        self.assignments.append(Assignment(
            plot=plot.id, soil=plot.soil, acres=plot.acres, crop=o.crop, plant=o.plant,
            harvest_from=o.harvest_from, harvest_to=o.harvest_to,
            exp_margin=round(o.mean * plot.acres), p10_margin=round(o.p10 * plot.acres)))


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
) -> PlanResult:
    """Greedy with random restarts; returns the best plan per the selection rule."""
    book = PriceBook(df, cfg, markets)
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
        m = evaluate(st.assignments, book.years, idx, cfg, p,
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
    params = {k: (str(v) if isinstance(v, date) else v) for k, v in asdict(p).items()}
    params["irrigation"] = cfg.irrigation
    params["turnaround_days"] = cfg.turnaround_days
    st.assignments.sort(key=lambda a: (a.plot, a.plant))
    return PlanResult(st.assignments, m, params, book.years, labour=st.labour,
                      plots=[(pl.id, pl.soil) for pl in plots])


def evaluate_calendar(
    df: pd.DataFrame, cfg: CropConfig, plots: list[Plot], markets: list[Market],
    p: SimParams, calendar: pd.DataFrame,
) -> dict:
    """Evaluate a user-supplied calendar (columns: plot, crop, plant [YYYY-MM-DD])."""
    book = PriceBook(df, cfg, markets)
    pl = {x.id: x for x in plots}
    idx: dict[tuple[str, date], Option] = {}
    assigns = []
    for row in calendar.itertuples(index=False):
        crop = cfg.crops[row.crop]
        d = pd.Timestamp(row.plant).date()
        price, n = book.prices(crop, d.month, d.day)
        hf, ht = harvest_window(d, crop, 0)
        m = crop.yield_t(cfg.irrigation) * 10 * price * crop.farmgate_discount - crop.total_cost_per_acre
        o = Option(crop.key, d, hf, ht, price, m, float(m.mean()), float(np.percentile(m, 10)), n)
        idx[(crop.key, d)] = o
        plot = pl[str(row.plot)]
        assigns.append(Assignment(plot.id, plot.soil, plot.acres, crop.key, d, hf, ht,
                                  round(o.mean * plot.acres), round(o.p10 * plot.acres)))
    return evaluate(assigns, book.years, idx, cfg, p)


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
    for a in df.itertuples(index=False):
        x0 = (a.plant - p.start).days
        w = (a.harvest_to - a.plant).days
        hs = (a.harvest_from - p.start).days
        y = ypos[a.plot]
        ax.barh(y, w, left=x0, height=0.72, color="#b6d5f8", edgecolor="white", linewidth=1)
        ax.barh(y, (a.harvest_to - a.harvest_from).days or 3, left=hs, height=0.72, color=BAR,
                edgecolor="white", linewidth=1)
        ax.text(x0 + 2, y, a.crop.replace("_", " "), va="center", ha="left", fontsize=6.5, color=INK)
    ax.set_yticks(range(len(plots)))
    ax.set_yticklabels([f"{pl} ({soil[pl]})" for pl in plots], fontsize=7, color=INK_2)
    ax.invert_yaxis()
    ax.set_title("Planting calendar (light = growing, dark = harvest window)"
                 + (f"   |   {title_note}" if title_note else ""), fontsize=10, color=INK, loc="left")
    days = len(res.labour)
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
