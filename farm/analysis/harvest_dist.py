"""Empirical distribution of the mandi price *at harvest* - the core primitive.

For a crop planted on (month, day), the harvest window in year Y is

    [plant + duration - harvest_span - pad,  plant + duration + pad]

(``harvest_span_days`` > 0 for multi-picking crops like chilli/brinjal). For each
historical year we take the median modal price over all days and chosen markets
inside that window -> one "harvest price" per year. The distribution across
years (median, p10..p90) and the share of years below the cost-of-production
breakeven are what the planting decision actually depends on.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from farm.config import Crop, CropConfig, Market
from farm.analysis.common import crop_prices

MIN_OBS_PER_WINDOW = 3


def daily_series(df: pd.DataFrame) -> pd.Series:
    """Median modal price across markets per date (index = DatetimeIndex, sorted)."""
    if df.empty:
        return pd.Series(dtype=float)
    return df.groupby("date")["modal_price"].median().sort_index()


def safe_date(year: int, month: int, day: int) -> date:
    """date(), clamping day 29-31 to the month's last day."""
    for d in (day, 30, 29, 28):
        try:
            return date(year, month, d)
        except ValueError:
            continue
    raise ValueError((year, month, day))


def harvest_window(plant: date, crop: Crop, pad: int) -> tuple[date, date]:
    end = plant + timedelta(days=crop.duration_days)
    start = end - timedelta(days=crop.harvest_span_days)
    return start - timedelta(days=pad), end + timedelta(days=pad)


class SeriesWindowMedian:
    """Fast repeated window-median queries on one daily series."""

    def __init__(self, s: pd.Series) -> None:
        self.dates = s.index.values.astype("datetime64[D]")
        self.values = s.to_numpy(dtype=float)

    def median(self, start: date, end: date) -> float:
        lo = np.searchsorted(self.dates, np.datetime64(start, "D"), side="left")
        hi = np.searchsorted(self.dates, np.datetime64(end, "D"), side="right")
        if hi - lo < MIN_OBS_PER_WINDOW:
            return float("nan")
        return float(np.median(self.values[lo:hi]))

    def years(self) -> list[int]:
        if len(self.dates) == 0:
            return []
        y0 = int(str(self.dates[0])[:4])
        y1 = int(str(self.dates[-1])[:4])
        return list(range(y0, y1 + 1))


def harvest_prices_by_year(
    wm: SeriesWindowMedian, crop: Crop, month: int, day: int, pad: int
) -> pd.Series:
    """{planting year -> median modal price in that year's harvest window} (NaN if no data)."""
    out = {}
    for y in wm.years():
        s, e = harvest_window(safe_date(y, month, day), crop, pad)
        out[y] = wm.median(s, e)
    return pd.Series(out, dtype=float)


@dataclass
class HarvestDist:
    crop: str
    plant_month: int
    plant_day: int
    harvest_from: str
    harvest_to: str
    n_years: int
    median: float
    p10: float
    p25: float
    p75: float
    p90: float
    breakeven: float
    frac_below_breakeven: float
    yearly: dict[int, float]
    price_source: str = "agmarknet"
    price_unit: str = "Rs/quintal"
    multi_year: bool = False
    method: str = "empirical"           # empirical | forecast | blend (as requested)
    price_model: str = "empirical"      # what actually produced the numbers (and why)
    price_floor: float = float("nan")   # Rs per price unit (MSP/FRP), NaN = none
    n_floored: int = 0                  # historical years lifted to the floor

    def row(self) -> dict:
        d = self.__dict__.copy()
        d.pop("yearly")
        return d


def distribution(
    df: pd.DataFrame,
    crop: Crop,
    markets: list[Market],
    month: int,
    day: int = 1,
    *,
    irrigation: str = "flood",
    pad: int = 10,
) -> HarvestDist:
    """Harvest-window price distribution for one crop x planting date."""
    wm = SeriesWindowMedian(daily_series(crop_prices(df, crop, markets)))
    yearly = harvest_prices_by_year(wm, crop, month, day, pad).dropna()
    s, e = harvest_window(safe_date(2001, month, day), crop, pad)  # template year for labels
    be = crop.breakeven_modal(irrigation)
    v = yearly.to_numpy()
    q = (np.percentile(v, [10, 25, 50, 75, 90]) if len(v) else [np.nan] * 5)
    return HarvestDist(
        crop=crop.key, plant_month=month, plant_day=day,
        harvest_from=s.strftime("%d %b"), harvest_to=e.strftime("%d %b"),
        n_years=len(v), p10=float(q[0]), p25=float(q[1]), median=float(q[2]),
        p75=float(q[3]), p90=float(q[4]), breakeven=float(be),
        frac_below_breakeven=float(np.mean(v < be)) if len(v) else float("nan"),
        yearly={int(k): float(x) for k, x in yearly.items()},
    )


def exp_margin_per_acre(crop: Crop, price: float, irrigation: str) -> float:
    """Expected margin per acre at a given price: per planting (sub-annual) or per year of
    life (multi-year: whole-life margin / crop_life_years)."""
    if not np.isfinite(price):
        return float("nan")
    rev = crop.life_units(irrigation) * crop.farmgate_discount * price
    m = rev - crop.life_cost()
    return m / crop.crop_life_years if crop.multi_year else m


def _summary(crop: Crop, month: int, day: int, v: np.ndarray, label: tuple[str, str],
             irrigation: str, yearly: dict[int, float], weights: np.ndarray | None = None) -> HarvestDist:
    be = crop.breakeven_modal(irrigation)
    if len(v) and weights is not None:
        rng = np.random.default_rng(0)
        v = rng.choice(v, size=20000, p=weights / weights.sum())
    q = np.percentile(v, [10, 25, 50, 75, 90]) if len(v) else [np.nan] * 5
    return HarvestDist(
        crop=crop.key, plant_month=month, plant_day=day, harvest_from=label[0], harvest_to=label[1],
        n_years=len(yearly), p10=float(q[0]), p25=float(q[1]), median=float(q[2]),
        p75=float(q[3]), p90=float(q[4]), breakeven=float(be),
        frac_below_breakeven=float(np.mean(v < be)) if len(v) else float("nan"),
        yearly=yearly, price_source=crop.price_source, price_unit=crop.price_unit,
        multi_year=crop.multi_year)


def next_plant_date(month: int, day: int, after: date | None = None) -> date:
    """The first (month, day) on or after ``after`` (default: today)."""
    a = after or date.today()
    d = safe_date(a.year, month, day)
    return d if d >= a else safe_date(a.year + 1, month, day)


def _floor(crop: Crop, values: dict[int, float], when: date | None) -> tuple[dict[int, float], float, int]:
    """Apply the crop's price floor (MSP/FRP) to a {year: price} map."""
    f = crop.floor_for(when)
    if not np.isfinite(f):
        return values, float("nan"), 0
    n = sum(1 for x in values.values() if x < f)
    return {y: max(x, f) for y, x in values.items()}, float(f), n


def distribution_any(
    df: pd.DataFrame, crop: Crop, markets: list[Market], month: int, day: int = 1, *,
    irrigation: str = "flood", pad: int = 10, method: str = "empirical", forecast=None,
    plant_year: int | None = None,
) -> HarvestDist:
    """Harvest-price distribution for any price source.

    agmarknet sub-annual -> :func:`distribution` (optionally blended with the forecast, see
    farm.forecast.integrate); agmarknet multi-year -> median over ``harvest_months`` per
    calendar year; manual_annual -> the annual series (Rs/quintal); scenario -> the
    probability-weighted scenario prices (n_years = 0).

    ``method`` empirical | forecast | blend. The forecast needs a ``forecast`` source
    (:class:`farm.forecast.integrate.ForecastSource`) and an absolute planting year
    (``plant_year``, default: the next such date from today); it only applies to agmarknet
    sub-annual crops whose harvest month is within the backtested horizon. Price floors
    (``price_floor_source``) apply to every price source.
    """
    if crop.price_source == "agmarknet" and not crop.multi_year:
        d = distribution(df, crop, markets, month, day, irrigation=irrigation, pad=pad)
        plant = (safe_date(plant_year, month, day) if plant_year else next_plant_date(month, day))
        hs, he = harvest_window(plant, crop, pad)
        from farm.forecast.integrate import FcPick, combine, harvest_mid
        mid = harvest_mid(hs, he)
        yearly, fl, nfl = _floor(crop, d.yearly, mid if crop.has_floor else None)
        v = np.array(list(yearly.values()), dtype=float)
        pick = (forecast.pick(crop.key, mid) if (forecast is not None and method != "empirical")
                else FcPick(False, "no forecast available" if method != "empirical" else "empirical"))
        vals, w, lab = combine(v, pick, method)
        if pick.use and np.isfinite(fl):
            vals = np.maximum(vals, fl)
        if not len(vals) and np.isfinite(fl):        # no mandi rows at all: price AT the floor
            vals, lab = np.array([fl]), "no mandi rows: priced at the floor"
        out = _summary(crop, month, day, vals, (d.harvest_from, d.harvest_to), irrigation, yearly, w)
        out.n_years = len(yearly)
        out.method, out.price_model, out.price_floor, out.n_floored = method, lab, fl, nfl
        return out
    months = crop.harvest_months or list(range(1, 13))
    label = (date(2001, min(months), 1).strftime("%b"), date(2001, max(months), 1).strftime("%b"))
    if crop.price_source == "agmarknet":
        s = daily_series(crop_prices(df, crop, markets))
        years = sorted(set(s.index.year)) if not s.empty else []
        from farm.analysis.simulate import annual_prices  # local import: avoid a cycle
        v = annual_prices(s, years, crop.harvest_months)
        yearly = {int(y): float(x) for y, x in zip(years, v) if np.isfinite(x)}
        yearly, fl, nfl = _floor(crop, yearly, None)
        out = _summary(crop, month, day, np.array(list(yearly.values())), label, irrigation, yearly)
        out.method, out.price_model, out.price_floor, out.n_floored = (
            method, "empirical (multi-year: annual median; no forecast)", fl, nfl)
        return out
    if crop.price_source == "manual_annual":
        yearly = {int(y): float(x) for y, x in sorted(crop.manual_prices.items())}
        yearly, fl, nfl = _floor(crop, yearly, None)
        out = _summary(crop, month, day, np.array(list(yearly.values())), ("annual", "series"),
                       irrigation, yearly)
        out.method, out.price_model, out.price_floor, out.n_floored = (
            method, "manual annual series (no forecast)", fl, nfl)
        return out
    prices = np.array([sc.price for sc in crop.scenarios])
    w = np.array([sc.probability for sc in crop.scenarios])
    fl = crop.floor_for(None)
    if np.isfinite(fl):
        prices = np.maximum(prices, fl)
    out = _summary(crop, month, day, prices, ("scenario", "table"), irrigation, {}, weights=w)
    out.method, out.price_model, out.price_floor = method, "scenario table (no forecast)", fl
    return out


def table_all(
    df: pd.DataFrame, cfg: CropConfig, markets: list[Market], day: int = 1,
    crops: list[str] | None = None, include_multi_year: bool = False,
    method: str = "empirical", forecast=None, start: date | None = None,
) -> pd.DataFrame:
    """Every enabled crop x each allowed planting month (agmarknet sub-annual crops), or one
    row per crop where the price does not depend on the planting month (multi-year,
    manual_annual, scenario). Planting dates are the next occurrence on/after ``start``
    (default today), which fixes the forecast horizon."""
    rows = []
    for key, crop in cfg.enabled(include_multi_year=include_multi_year).items():
        if crops and key not in crops:
            continue
        months = sorted(crop.planting_months)
        if crop.multi_year or crop.price_source != "agmarknet":
            months = months[:1]
        for m in months:
            py = next_plant_date(m, day, start).year
            rows.append(distribution_any(df, crop, markets, m, day, irrigation=cfg.irrigation,
                                         pad=cfg.harvest_window_pad_days, method=method,
                                         forecast=forecast, plant_year=py).row())
    return pd.DataFrame(rows)
