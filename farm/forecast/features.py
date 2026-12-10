"""Features and targets for the monthly forecast - ALL feature code lives here.

One row = (commodity, scope, origin month t, horizon h). Everything in a row uses data up
to and including month t only (no look-ahead); the seasonal index is recomputed from the
training window inside each backtest fold (:func:`attach_seasonal_index`).

Prices are pooled across commodities with very different levels, so price features are
expressed in **log terms relative to the origin price** ``lp0 = log(price_t)``.

==================  ==============================================================
feature             definition (lp = log monthly modal price of this series)
==================  ==============================================================
lp0                 log price at the origin (level; lets trees learn level effects)
lag_k (k=1,2,3,6,12) lp[t-k] - lp0
rm_k (k=3,6,12)     mean(lp[t-k+1..t]) - lp0     (rolling mean, relative)
rs_k (k=3,6,12)     std(lp[t-k+1..t])            (rolling volatility)
rel12               lp0 - mean(lp[t-11..t])      ("price relative to its 12-month mean")
yoy                 lp0 - lp[t-12]               (year-over-year log ratio)
moy_sin, moy_cos    origin calendar month, cyclical
tgt_sin, tgt_cos    target calendar month (t+h), cyclical
si_target           log seasonal index of the target month (seasonality.py definition)
si_delta            si_target - log seasonal index of the origin month
arr_rel_0/1/2       log arrivals at t, t-1, t-2 minus their 12-month mean (NaN if no arrivals)
arr_trend3          mean(log arr[t-2..t]) - mean(log arr[t-5..t-3])
state_spread        lp_state[t] - lp0 (district/local series; NaN for the state series)
state_chg3          lp_state[t] - lp_state[t-3]
bench_spread        lp_Nashik[t] - lp0 (onion only; NaN otherwise)
bench_chg3          lp_Nashik[t] - lp_Nashik[t-3]
h                   horizon in months
commodity, scope_kind  categorical (pooled training across series)
==================  ==============================================================

Target ``y = lp[t+h] - lp0`` (log return); the implied price level is ``price_t * exp(y)``.
Extra columns used by the baselines: ``sn_point`` (seasonal-naive log return:
``lp[t+h-12] - lp0 + trend12`` with ``trend12 = log mean(price[t-11..t]) - log
mean(price[t-23..t-12])``) and ``target_month``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from farm.forecast import HORIZONS
from farm.forecast.series import SCOPE_STATE, scope_kind

LAGS = (1, 2, 3, 6, 12)
WINDOWS = (3, 6, 12)
NUMERIC_FEATURES = (
    ["lp0"] + [f"lag_{k}" for k in LAGS] + [f"rm_{k}" for k in WINDOWS] + [f"rs_{k}" for k in WINDOWS]
    + ["rel12", "yoy", "moy_sin", "moy_cos", "tgt_sin", "tgt_cos", "si_target", "si_delta",
       "arr_rel_0", "arr_rel_1", "arr_rel_2", "arr_trend3", "state_spread", "state_chg3",
       "bench_spread", "bench_chg3", "h"])
CATEGORICAL_FEATURES = ["commodity", "scope_kind"]
KEY = ["commodity", "scope", "origin"]


def _roll(g, col: str, w: int, fn: str, minp: int):
    return g[col].transform(lambda s: getattr(s.rolling(w, min_periods=minp), fn)())


def origin_features(panel: pd.DataFrame, bench: pd.DataFrame | None = None) -> pd.DataFrame:
    """Horizon-independent features per (commodity, scope, origin month)."""
    p = panel.sort_values(["commodity", "scope", "month"]).reset_index(drop=True).copy()
    p["lp"] = np.log(p["price"].where(p["price"] > 0))
    arr = pd.to_numeric(p["arrivals"], errors="coerce")
    p["la"] = np.log(arr.where(arr > 0))
    g = p.groupby(["commodity", "scope"], sort=False)
    f = pd.DataFrame({"commodity": p["commodity"], "scope": p["scope"], "origin": p["month"],
                      "price0": p["price"], "lp0": p["lp"]})
    for k in LAGS:
        f[f"lag_{k}"] = g["lp"].shift(k) - p["lp"]
    for w in WINDOWS:
        f[f"rm_{w}"] = _roll(g, "lp", w, "mean", max(2, w // 2)) - p["lp"]
        f[f"rs_{w}"] = _roll(g, "lp", w, "std", max(2, w // 2))
    f["rel12"] = -f["rm_12"]
    f["yoy"] = -f["lag_12"]
    mo = p["month"].dt.month
    f["moy_sin"], f["moy_cos"] = np.sin(2 * np.pi * mo / 12), np.cos(2 * np.pi * mo / 12)
    # arrivals
    la_mean12 = _roll(g, "la", 12, "mean", 6)
    p["arr_rel"] = p["la"] - la_mean12
    g = p.groupby(["commodity", "scope"], sort=False)
    f["arr_rel_0"] = p["arr_rel"]
    f["arr_rel_1"] = g["arr_rel"].shift(1)
    f["arr_rel_2"] = g["arr_rel"].shift(2)
    la3 = _roll(g, "la", 3, "mean", 2)
    p["la3"] = la3
    f["arr_trend3"] = la3 - p.groupby(["commodity", "scope"], sort=False)["la3"].shift(3)
    # seasonal-naive trend (price-level means, not log means)
    p["pm12"] = _roll(g, "price", 12, "mean", 9)
    f["trend12"] = np.log(p["pm12"]) - np.log(p.groupby(["commodity", "scope"], sort=False)["pm12"].shift(12))
    # state series as a feature
    st = p.loc[p["scope"] == SCOPE_STATE, ["commodity", "month", "lp"]].sort_values(["commodity", "month"])
    st["st_chg3"] = st["lp"] - st.groupby("commodity")["lp"].shift(3)
    st = st.rename(columns={"month": "origin", "lp": "lp_state"})
    f = f.merge(st, on=["commodity", "origin"], how="left")
    is_state = f["scope"] == SCOPE_STATE
    f["state_spread"] = (f["lp_state"] - f["lp0"]).where(~is_state)
    f["state_chg3"] = f.pop("st_chg3").where(~is_state)
    f = f.drop(columns="lp_state")
    # Nashik onion benchmark
    f["bench_spread"] = np.nan
    f["bench_chg3"] = np.nan
    if bench is not None and not bench.empty:
        b = bench.sort_values("month").set_index("month")["price"]
        b = b.reindex(pd.date_range(b.index.min(), b.index.max(), freq="MS"))
        lb = np.log(b)
        bdf = pd.DataFrame({"origin": lb.index, "lb": lb.values, "lb3": (lb - lb.shift(3)).values})
        on = f["commodity"] == "onion"
        m = f.loc[on, ["origin"]].merge(bdf, on="origin", how="left")
        f.loc[on, "bench_spread"] = (m["lb"].to_numpy() - f.loc[on, "lp0"].to_numpy())
        f.loc[on, "bench_chg3"] = m["lb3"].to_numpy()
    f["scope_kind"] = f["scope"].map(scope_kind)
    return f


def build_rows(panel: pd.DataFrame, bench: pd.DataFrame | None = None,
               horizons=HORIZONS) -> pd.DataFrame:
    """Rows for every (series, origin with a price, h). ``y`` / ``price_fut`` are NaN when
    the target month is not observed (yet) - such rows are only used for forecasting."""
    if panel.empty:
        return pd.DataFrame()
    base = origin_features(panel, bench)
    base = base.sort_values(["commodity", "scope", "origin"]).reset_index(drop=True)
    g = base.groupby(["commodity", "scope"], sort=False)["lp0"]
    out = []
    for h in horizons:
        r = base.copy()
        r["h"] = h
        r["target_month"] = r["origin"] + pd.DateOffset(months=h)
        lp_fut = g.shift(-h)
        r["y"] = lp_fut - r["lp0"]
        r["price_fut"] = np.exp(lp_fut)
        r["sn_point"] = g.shift(12 - h) - r["lp0"] + r["trend12"]
        tm = r["target_month"].dt.month
        r["tgt_sin"], r["tgt_cos"] = np.sin(2 * np.pi * tm / 12), np.cos(2 * np.pi * tm / 12)
        out.append(r[r["lp0"].notna()])
    rows = pd.concat(out, ignore_index=True)
    # targets beyond a series' last month: lp_fut is NaN via shift; nothing else to do
    rows["si_target"] = np.nan
    rows["si_delta"] = np.nan
    return rows


def seasonal_index_table(panel: pd.DataFrame) -> pd.DataFrame:
    """[commodity, scope, cal_month, log_si] using farm.analysis.seasonality.seasonal_index
    on the monthly panel (one observation per month; years with >= 8 months)."""
    from farm.analysis.seasonality import seasonal_index
    d = panel.dropna(subset=["price"])
    if d.empty:
        return pd.DataFrame(columns=["commodity", "scope", "cal_month", "log_si"])
    idx = seasonal_index(pd.DataFrame({"commodity": d["commodity"], "variety": "", "market": d["scope"],
                                       "date": d["month"], "modal_price": d["price"]}))
    return pd.DataFrame({"commodity": idx["commodity"], "scope": idx["market"],
                         "cal_month": idx["month"], "log_si": np.log(idx["index"])})


def attach_seasonal_index(rows: pd.DataFrame, si: pd.DataFrame) -> pd.DataFrame:
    """Fill si_target / si_delta from a seasonal-index table (computed on training data)."""
    r = rows.drop(columns=["si_target", "si_delta"], errors="ignore")
    if si.empty:
        return r.assign(si_target=np.nan, si_delta=np.nan)
    s = si.set_index(["commodity", "scope", "cal_month"])["log_si"]
    kt = pd.MultiIndex.from_arrays([r["commodity"], r["scope"], r["target_month"].dt.month])
    ko = pd.MultiIndex.from_arrays([r["commodity"], r["scope"], r["origin"].dt.month])
    st = s.reindex(kt).to_numpy()
    so = s.reindex(ko).to_numpy()
    return r.assign(si_target=st, si_delta=st - so)
