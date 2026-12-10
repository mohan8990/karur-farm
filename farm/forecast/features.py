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
---- weather (WEATHER_FEATURES; off with forecast.use_weather: false / --no-weather) ----
rain_anom_1         rain anomaly of the origin month at the series' weather point:
                    log((rain + 1) / (normal + 1)), normal = 1991-2020 mean of that
                    calendar month (farm/ingest/weather.py)
rain_anom_3         same, pooled over months t-2..t: log((sum rain + 1) / (sum normal + 1))
ne_anom_last        pooled anomaly of the most recent COMPLETED NE monsoon (Oct-Dec):
                    Oct-Dec of year(t) if t is December, else of year(t) - 1
swm_anom_last       pooled anomaly of the most recent COMPLETED SW monsoon (Jun-Sep):
                    Jun-Sep of year(t) if month(t) >= 9, else of year(t) - 1
tmax_anom_1         mean daily max temperature of month t minus its normal (deg C)
et0_anom_3          log((sum ET0 t-2..t + 1) / (sum normal + 1))
bench_rain_anom_3   rain_anom_3 at Nashik (onion only; NaN otherwise)
outlook_cat         IMD seasonal outlook AS ISSUED (config/outlook.yaml): the latest
                    outlook issued on or before the last day of month t for a season
                    that has not ended by then; below = -1, normal = 0, above = +1
                    (ordinal); NaN when none is on file (farm/forecast/outlook.py)
==================  ==============================================================

Weather point of a series: ``district:<name>`` -> the point listing that district in
config/weather_points.yaml; ``local``, ``state:TN`` and districts without a point -> the
farm point. A weather value is used only for COMPLETE months (every day present), and
every window ends at the origin month, so no weather feature looks ahead. All weather
features are NaN when no weather data is on disk: the GBM handles NaN natively, ridge
median-imputes and adds missing-indicators.

Target ``y = lp[t+h] - lp0`` (log return); the implied price level is ``price_t * exp(y)``.
Extra columns used by the baselines: ``sn_point`` (seasonal-naive log return:
``lp[t+h-12] - lp0 + trend12`` with ``trend12 = log mean(price[t-11..t]) - log
mean(price[t-23..t-12])``) and ``target_month``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from farm.forecast import HORIZONS
from farm.forecast.series import SCOPE_STATE, scope_kind

LAGS = (1, 2, 3, 6, 12)
WINDOWS = (3, 6, 12)
BASE_NUMERIC_FEATURES = (
    ["lp0"] + [f"lag_{k}" for k in LAGS] + [f"rm_{k}" for k in WINDOWS] + [f"rs_{k}" for k in WINDOWS]
    + ["rel12", "yoy", "moy_sin", "moy_cos", "tgt_sin", "tgt_cos", "si_target", "si_delta",
       "arr_rel_0", "arr_rel_1", "arr_rel_2", "arr_trend3", "state_spread", "state_chg3",
       "bench_spread", "bench_chg3", "h"])
WEATHER_FEATURES = ["rain_anom_1", "rain_anom_3", "ne_anom_last", "swm_anom_last", "tmax_anom_1",
                    "et0_anom_3", "bench_rain_anom_3", "outlook_cat"]
#: default feature set (forecast.use_weather: true)
NUMERIC_FEATURES = BASE_NUMERIC_FEATURES + WEATHER_FEATURES
CATEGORICAL_FEATURES = ["commodity", "scope_kind"]
KEY = ["commodity", "scope", "origin"]


def numeric_features(use_weather: bool = True) -> list[str]:
    """The numeric model inputs: base features, plus the weather block if ``use_weather``."""
    return list(NUMERIC_FEATURES if use_weather else BASE_NUMERIC_FEATURES)


@dataclass
class WeatherInputs:
    """What the weather features need: the monthly weather table
    (farm.ingest.weather.MONTHLY_COLUMNS), a scope -> weather-point mapping, the onion
    benchmark point and the IMD outlook table (farm.forecast.outlook)."""

    monthly: pd.DataFrame
    point_for_scope: Callable[[str], str]
    bench_point: str | None = None
    outlook: pd.DataFrame | None = None
    source: str = "none"


def load_weather_inputs(paths) -> WeatherInputs:
    """Monthly weather (real, else synthetic) + mapping + outlooks from the project."""
    from farm.forecast.outlook import load_outlooks
    from farm.ingest.weather import load_monthly, load_weather_config
    wc = load_weather_config(paths.config / "weather_points.yaml")
    monthly, src = load_monthly(paths)
    op = paths.config / "outlook.yaml"
    outlook = load_outlooks(op) if op.exists() else None

    def point_for_scope(scope: str) -> str:
        kind, _, name = scope.partition(":")
        return wc.point_for_district(name) if kind == "district" else wc.fallback
    return WeatherInputs(monthly, point_for_scope, wc.benchmark_onion, outlook, src)


def _pooled(rain: pd.Series, normal: pd.Series, ok: pd.Series, window: int) -> pd.Series:
    """log((sum rain + 1) / (sum normal + 1)) over the last ``window`` months, NaN unless
    every month in the window is complete. Inputs are on a complete monthly grid."""
    r = rain.rolling(window, min_periods=window).sum()
    n = normal.rolling(window, min_periods=window).sum()
    good = ok.astype(float).rolling(window, min_periods=window).sum() == window
    return np.log((r + 1) / (n + 1)).where(good)


def weather_point_features(monthly: pd.DataFrame) -> pd.DataFrame:
    """[point, origin, rain_anom_1, rain_anom_3, ne_anom_last, swm_anom_last, tmax_anom_1,
    et0_anom_3] for every month of every point. Uses months <= origin only."""
    cols = ["point", "origin", "rain_anom_1", "rain_anom_3", "ne_anom_last", "swm_anom_last",
            "tmax_anom_1", "et0_anom_3"]
    if monthly is None or monthly.empty:
        return pd.DataFrame(columns=cols)
    out = []
    for pt, g in monthly.groupby("point", sort=False):
        g = g.sort_values("month").set_index("month")
        g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="MS"))
        ok = g["complete"].fillna(False).astype(bool)
        rain, rn = g["rain_mm"].astype(float), g["rain_normal"].astype(float)
        f = pd.DataFrame(index=g.index)
        f["rain_anom_1"] = g["rain_anom"].astype(float).where(ok)
        f["rain_anom_3"] = _pooled(rain, rn, ok, 3)
        f["tmax_anom_1"] = g["tmax_anom"].astype(float).where(ok)
        f["et0_anom_3"] = _pooled(g["et0_sum"].astype(float), g["et0_normal"].astype(float), ok, 3)
        # season totals, indexed by the season's last month (Dec / Sep)
        ond = _pooled(rain, rn, ok, 3)
        jjas = _pooled(rain, rn, ok, 4)
        ne_by_year = ond[ond.index.month == 12]
        ne_by_year.index = ne_by_year.index.year
        sw_by_year = jjas[jjas.index.month == 9]
        sw_by_year.index = sw_by_year.index.year
        yr, mo = f.index.year, f.index.month
        f["ne_anom_last"] = ne_by_year.reindex(np.where(mo == 12, yr, yr - 1)).to_numpy()
        f["swm_anom_last"] = sw_by_year.reindex(np.where(mo >= 9, yr, yr - 1)).to_numpy()
        f["point"] = pt
        out.append(f.rename_axis("origin").reset_index())
    return pd.concat(out, ignore_index=True)[cols]


def add_weather_features(f: pd.DataFrame, wx: "WeatherInputs | None") -> pd.DataFrame:
    """Attach WEATHER_FEATURES to the origin-feature frame ``f`` (NaN without data)."""
    for c in WEATHER_FEATURES:
        f[c] = np.nan
    if wx is None:
        return f
    if wx.monthly is not None and not wx.monthly.empty:
        wf = weather_point_features(wx.monthly)
        f["_pt"] = f["scope"].map(wx.point_for_scope)
        m = f[["_pt", "origin"]].merge(wf.rename(columns={"point": "_pt"}), on=["_pt", "origin"], how="left")
        for c in ("rain_anom_1", "rain_anom_3", "ne_anom_last", "swm_anom_last", "tmax_anom_1", "et0_anom_3"):
            f[c] = m[c].to_numpy()
        f = f.drop(columns="_pt")
        if wx.bench_point:
            b = wf[wf["point"] == wx.bench_point][["origin", "rain_anom_3"]]
            on = (f["commodity"] == "onion").to_numpy()
            if on.any() and not b.empty:
                mb = f.loc[on, ["origin"]].merge(b, on="origin", how="left")
                f.loc[on, "bench_rain_anom_3"] = mb["rain_anom_3"].to_numpy()
    if wx.outlook is not None and len(wx.outlook):
        from farm.forecast.outlook import outlook_codes
        months = pd.Series(f["origin"].unique())
        codes = dict(zip(months, outlook_codes(wx.outlook, months)))
        f["outlook_cat"] = f["origin"].map(codes).astype(float)
    return f


def _roll(g, col: str, w: int, fn: str, minp: int):
    return g[col].transform(lambda s: getattr(s.rolling(w, min_periods=minp), fn)())


def origin_features(panel: pd.DataFrame, bench: pd.DataFrame | None = None,
                    weather: "WeatherInputs | None" = None) -> pd.DataFrame:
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
    return add_weather_features(f, weather)


def build_rows(panel: pd.DataFrame, bench: pd.DataFrame | None = None,
               horizons=HORIZONS, weather: "WeatherInputs | None" = None) -> pd.DataFrame:
    """Rows for every (series, origin with a price, h). ``y`` / ``price_fut`` are NaN when
    the target month is not observed (yet) - such rows are only used for forecasting."""
    if panel.empty:
        return pd.DataFrame()
    base = origin_features(panel, bench, weather)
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
