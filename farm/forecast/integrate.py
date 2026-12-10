"""Turn the latest quantile forecast into harvest-price samples for harvest_dist/simulate.

Methods (``--method``):
* ``empirical`` - the historical harvest-window prices only (the original model).
* ``forecast``  - samples from the selected model's q10/q50/q90 for the harvest month
                  at its effective horizon from the origin.
* ``blend``     - 50/50 mixture of forecast and empirical (default).

The forecast is used only when it is *backtested and conditional*: the harvest month is
1..9 months after the origin AND the selected model for that (commodity, horizon) is not
climatology. Otherwise (beyond the tested range, or climatology selected - climatology IS
the empirical distribution) every method falls back to ``empirical`` and says why.

Sampling: the quantile function is piecewise linear in log price through
(0.1, q10), (0.5, q50), (0.9, q90) and extrapolated linearly beyond with the end
slopes (u clipped to [0.02, 0.98]).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from farm.forecast import MAX_H
from farm.forecast.predict import load_forecast, months_between

METHODS = ("empirical", "forecast", "blend")
N_SAMPLES = 1000


def quantile_fn(q10: float, q50: float, q90: float, u: np.ndarray) -> np.ndarray:
    """Price at probability levels ``u`` from three quantiles (log-linear interpolation)."""
    lq = np.log([q10, q50, q90])
    u = np.clip(np.asarray(u, dtype=float), 0.02, 0.98)
    lo_slope = (lq[1] - lq[0]) / 0.4
    hi_slope = (lq[2] - lq[1]) / 0.4
    out = np.where(u <= 0.5, lq[1] - (0.5 - u) * lo_slope, lq[1] + (u - 0.5) * hi_slope)
    return np.exp(out)


def samples(q10: float, q50: float, q90: float, n: int = N_SAMPLES) -> np.ndarray:
    u = (np.arange(n) + 0.5) / n
    return quantile_fn(q10, q50, q90, u)


@dataclass
class FcPick:
    """The forecast to use for one harvest month, or why not."""

    use: bool
    reason: str
    model: str = "climatology"
    horizon: int = 0
    q10: float = float("nan")
    q50: float = float("nan")
    q90: float = float("nan")

    @property
    def label(self) -> str:
        return f"{self.model} h={self.horizon}" if self.use else f"empirical ({self.reason})"


class ForecastSource:
    """reports/forecast_latest.parquet (``from_origin`` rows of one scope) as a lookup."""

    def __init__(self, table: pd.DataFrame, scope: str = "local") -> None:
        t = table[(table["kind"] == "from_origin") & (table["scope"] == scope)] if not table.empty else table
        self.table = t
        self.origin = pd.Timestamp(t["origin"].max()) if not t.empty else None
        self._idx = {(r.crop, pd.Timestamp(r.target_month)): r for r in t.itertuples(index=False)}

    @classmethod
    def load(cls, reports, scope: str = "local") -> "ForecastSource | None":
        t = load_forecast(reports)
        return cls(t, scope) if not t.empty else None

    def pick(self, crop: str, harvest_mid: date) -> FcPick:
        if self.origin is None:
            return FcPick(False, "no forecast")
        h = months_between(self.origin, harvest_mid)
        if h < 1:
            return FcPick(False, f"harvest month is not after the origin {self.origin:%Y-%m}")
        if h > MAX_H:
            return FcPick(False, f"beyond tested range: h={h} > {MAX_H}")
        r = self._idx.get((crop, pd.Timestamp(harvest_mid).to_period("M").to_timestamp()))
        if r is None:
            return FcPick(False, "no forecast for this crop/month")
        if r.model == "climatology":
            return FcPick(False, f"climatology selected at h={h}", "climatology", h)
        return FcPick(True, r.reason, r.model, h, float(r.q10), float(r.q50), float(r.q90))


def harvest_mid(start: date, end: date) -> date:
    return start + (end - start) / 2


def combine(empirical: np.ndarray, pick: FcPick, method: str) -> tuple[np.ndarray, np.ndarray | None, str]:
    """(values, weights or None, label) for a harvest distribution."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}")
    if method == "empirical" or not pick.use:
        return empirical, None, "empirical" if method == "empirical" else pick.label
    fc = samples(pick.q10, pick.q50, pick.q90)
    if method == "forecast" or len(empirical) == 0:
        return fc, None, f"forecast: {pick.model} h={pick.horizon}"
    v = np.concatenate([empirical, fc])
    w = np.concatenate([np.full(len(empirical), 0.5 / len(empirical)), np.full(len(fc), 0.5 / len(fc))])
    return v, w, f"blend 50/50: {pick.model} h={pick.horizon} + empirical"


def rank_mapped(empirical: np.ndarray, pick: FcPick) -> np.ndarray:
    """Forecast prices aligned to historical years by rank: the year whose empirical price
    is at percentile u gets the forecast's u-quantile. Keeps the bootstrap's cross-crop
    year structure (a bad year stays bad) while using the forecast's distribution."""
    n = len(empirical)
    ranks = pd.Series(empirical).rank(method="average").to_numpy()
    u = (ranks - 0.5) / n
    return quantile_fn(pick.q10, pick.q50, pick.q90, u)
