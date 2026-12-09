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


def table_all(
    df: pd.DataFrame, cfg: CropConfig, markets: list[Market], day: int = 1,
    crops: list[str] | None = None,
) -> pd.DataFrame:
    """Every enabled crop x each allowed planting month."""
    rows = []
    for key, crop in cfg.enabled().items():
        if crops and key not in crops:
            continue
        for m in sorted(crop.planting_months):
            rows.append(distribution(df, crop, markets, m, day, irrigation=cfg.irrigation,
                                     pad=cfg.harvest_window_pad_days).row())
    return pd.DataFrame(rows)
