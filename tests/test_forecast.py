"""Forecasting: features, backtest loop, model selection, staleness, price floors, blend."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from conftest import REPO, copy_project
from farm.config import load_crops, load_floor_series, load_markets, load_plots
from farm.forecast import BEYOND_LABEL
from farm.forecast.backtest import BacktestConfig, choose, run_backtest, verdict
from farm.forecast.features import attach_seasonal_index, build_rows, seasonal_index_table
from farm.forecast.integrate import ForecastSource, combine, quantile_fn, rank_mapped
from farm.forecast.predict import run_forecast

CFG = load_crops(REPO / "config" / "crops.yaml")


def make_panel(years: int = 8, commodities=("onion", "tomato"), scopes=("local", "state:TN"),
               seed: int = 0) -> pd.DataFrame:
    """Small synthetic monthly panel: seasonal cosine + AR(1) + trend, per commodity/scope."""
    rng = np.random.default_rng(seed)
    months = pd.date_range("2016-01-01", periods=12 * years, freq="MS")
    rows = []
    for ci, c in enumerate(commodities):
        ar = 0.0
        shared = []
        for t, m in enumerate(months):
            ar = 0.8 * ar + rng.normal(0, 0.08)
            shared.append(np.log(1000 * (ci + 1)) + 0.03 * t / 12 + 0.3 * np.cos(2 * np.pi * (m.month - 10) / 12) + ar)
        for s in scopes:
            off = rng.normal(0, 0.05)
            lp = np.array(shared) + off + rng.normal(0, 0.03, len(months))
            arr = np.exp(3 - 0.8 * (lp - np.mean(lp)) + rng.normal(0, 0.1, len(months)))
            rows.append(pd.DataFrame({"commodity": c, "scope": s, "month": months,
                                      "price": np.exp(lp), "arrivals": arr}))
    return pd.concat(rows, ignore_index=True)


# ------------------------------------------------------------------ features
def test_feature_construction_and_no_lookahead():
    panel = make_panel(years=4)
    rows = build_rows(panel, None, horizons=(1, 3))
    s = panel[(panel.commodity == "onion") & (panel.scope == "local")].set_index("month")["price"]
    lp = np.log(s)
    t = pd.Timestamp("2018-06-01")
    r = rows[(rows.commodity == "onion") & (rows.scope == "local") & (rows.origin == t) & (rows.h == 3)].iloc[0]
    assert r["lp0"] == pytest.approx(lp[t])
    assert r["lag_1"] == pytest.approx(lp[t - pd.DateOffset(months=1)] - lp[t])
    assert r["lag_12"] == pytest.approx(lp[t - pd.DateOffset(months=12)] - lp[t])
    assert r["yoy"] == pytest.approx(-r["lag_12"])
    assert r["rm_3"] == pytest.approx(lp[t - pd.DateOffset(months=2):t].mean() - lp[t])
    assert r["y"] == pytest.approx(lp[t + pd.DateOffset(months=3)] - lp[t])
    assert r["target_month"] == pd.Timestamp("2018-09-01")
    # seasonal naive: same month last year x 12-month trend
    p = s
    trend = np.log(p[t - pd.DateOffset(months=11):t].mean()) - np.log(p[t - pd.DateOffset(months=23):t - pd.DateOffset(months=12)].mean())
    assert r["sn_point"] == pytest.approx(lp[pd.Timestamp("2017-09-01")] - lp[t] + trend)
    # the state series is a feature for non-state scopes only
    st = np.log(panel[(panel.commodity == "onion") & (panel.scope == "state:TN")].set_index("month")["price"])
    assert r["state_spread"] == pytest.approx(st[t] - lp[t])
    rs = rows[(rows.scope == "state:TN")]
    assert rs["state_spread"].isna().all()
    assert r["arr_rel_0"] == r["arr_rel_0"]          # arrivals present -> finite
    # no look-ahead: changing the future must not change origin features
    p2 = panel.copy()
    fut = (p2.month > t)
    p2.loc[fut, "price"] *= 3.0
    r2 = build_rows(p2, None, horizons=(3,))
    r2 = r2[(r2.commodity == "onion") & (r2.scope == "local") & (r2.origin == t)].iloc[0]
    for f in ("lp0", "lag_1", "rm_12", "rs_6", "arr_rel_0", "arr_trend3", "state_spread", "sn_point"):
        assert r2[f] == pytest.approx(r[f], nan_ok=True), f
    assert r2["y"] != pytest.approx(r["y"])
    # seasonal index attaches by target/origin calendar month
    si = seasonal_index_table(panel)
    r3 = attach_seasonal_index(rows, si)
    assert r3["si_target"].notna().mean() > 0.9
    # onion peaks in Oct in this panel -> the Oct seasonal index is the highest
    sio = si[(si.commodity == "onion") & (si.scope == "local")].set_index("cal_month")["log_si"]
    assert sio.idxmax() in (9, 10, 11)


# ------------------------------------------------------------------ backtest
def test_backtest_loop_small_series():
    panel = make_panel(years=7, commodities=("onion",), scopes=("local",))
    res = run_backtest(panel, None, BacktestConfig(max_train_rows=5000, min_origins=12))
    assert [f["test_year"] for f in res.folds] == [2021, 2022]     # first+4 .. last-1
    for f in res.folds:
        assert f["train_rows"] > 0 and f["test_rows"] > 0
    m = res.metrics
    assert set(m["model"]) == {"climatology", "seasonal_naive", "gbm_quantile", "ridge"}
    assert set(m["horizon"]) == set(range(1, 10))
    # every model is scored on exactly the same rows
    assert m.groupby(["scope", "horizon"])["n"].nunique().eq(1).all()
    assert m["coverage"].between(0, 1).all() and (m["mape"] >= 0).all()
    assert np.allclose(m.loc[m.model == "seasonal_naive", "skill"], 0.0)
    # training never sees a target after its cutoff: predictions only for test years
    assert set(res.preds["origin"].dt.year) == {2021, 2022}
    ch = res.selection["choices"]["onion"]
    assert set(ch) == {str(h) for h in range(1, 10)}
    assert all(v["model"] in ("climatology", "seasonal_naive", "gbm_quantile", "ridge") for v in ch.values())
    assert verdict(ch).endswith(".")


def test_backtest_with_too_little_history_falls_back_to_climatology():
    panel = make_panel(years=2, commodities=("onion",), scopes=("local",))
    res = run_backtest(panel, None, BacktestConfig())
    assert res.folds == [] and res.metrics.empty
    ch = res.selection["choices"]["onion"]
    assert all(v["model"] == "climatology" for v in ch.values())
    assert "history" in ch["1"]["reason"]
    assert "climatology" in verdict(ch)


# ------------------------------------------------------------------ selection rules
def _ev(clim=1.0, sn=1.0, gbm=None, ridge=None, n=60):
    ev = {"climatology": {"pinball": clim, "n_origins": n}, "seasonal_naive": {"pinball": sn, "n_origins": n}}
    if gbm is not None:
        ev["gbm_quantile"] = {"pinball": gbm, "n_origins": n}
    if ridge is not None:
        ev["ridge"] = {"pinball": ridge, "n_origins": n}
    return ev


def test_model_selection_margin_and_min_origins():
    cfg = BacktestConfig(margin=0.05, min_origins=24, min_history_months=36)
    assert choose(_ev(clim=1.2, sn=1.0, gbm=0.96), 100, cfg)["model"] == "seasonal_naive"   # 4% < margin
    assert choose(_ev(clim=1.2, sn=1.0, gbm=0.94), 100, cfg)["model"] == "gbm_quantile"     # 6% >= margin
    assert choose(_ev(clim=1.2, sn=1.0, gbm=0.80, n=20), 100, cfg)["model"] == "seasonal_naive"  # < 24 origins
    assert "origins" in choose(_ev(clim=1.2, sn=1.0, gbm=0.80, n=20), 100, cfg)["reason"]
    assert choose(_ev(clim=0.8, sn=1.0, gbm=0.9), 100, cfg)["model"] == "climatology"      # beats SN, not clim
    assert choose(_ev(clim=1.2, sn=1.0, gbm=0.90, ridge=0.85), 100, cfg)["model"] == "ridge"
    assert choose(_ev(clim=0.5, sn=1.0, gbm=0.1), 30, cfg)["model"] == "climatology"       # < 36 months
    assert choose({}, 100, cfg)["model"] == "climatology"                                  # no evidence
    # the margin is configurable
    assert choose(_ev(clim=1.2, sn=1.0, gbm=0.96), 100, BacktestConfig(margin=0.02))["model"] == "gbm_quantile"


# ------------------------------------------------------------------ staleness
def _selection(model: str = "gbm_quantile") -> dict:
    return {"choices": {"onion": {str(h): {"model": model, "reason": "test"} for h in range(1, 10)}}}


def test_staleness_labelling():
    panel = make_panel(years=5, commodities=("onion",), scopes=("local",))   # 2016-01 .. 2020-12
    stale = run_forecast(panel, None, CFG, _selection(), today=date(2021, 12, 15), max_train_rows=5000)
    t = stale.table
    assert stale.origin == pd.Timestamp("2020-12-01") and stale.lag_months == 12
    assert (t["crop_status"] == BEYOND_LABEL).all()
    fo = t[t.kind == "from_origin"]
    assert sorted(fo.horizon.unique()) == list(range(1, 10)) and fo["target_in_past"].all()
    assert set(fo.model) == {"gbm_quantile"} and set(fo.crop) == {"small_onion"}
    ft = t[t.kind == "from_today"]
    assert (ft.horizon > 9).all() and (ft.model == "climatology").all() and (ft.label == BEYOND_LABEL).all()
    assert (fo.q10 <= fo.q50).all() and (fo.q50 <= fo.q90).all()
    fresh = run_forecast(panel, None, CFG, _selection(), today=date(2021, 1, 10), max_train_rows=5000)
    assert fresh.lag_months == 1
    assert (fresh.table["crop_status"] == "within tested range").all()
    ft = fresh.table[fresh.table.kind == "from_today"]
    within = ft[ft.horizon <= 9]
    assert len(within) and (within.model == "gbm_quantile").all() and (within.label == "").all()
    assert ft[ft.horizon > 9]["label"].eq(BEYOND_LABEL).all()
    # an explicit origin before the data end; after it is refused
    early = run_forecast(panel, None, CFG, None, origin="2019-06", today=date(2021, 1, 10))
    assert early.origin == pd.Timestamp("2019-06-01")
    assert set(early.table.model) == {"climatology"}                  # no selection -> climatology
    with pytest.raises(ValueError):
        run_forecast(panel, None, CFG, None, origin="2023-01")


# ------------------------------------------------------------------ price floors
def test_price_floor_mechanism(tmp_path):
    f = tmp_path / "floor.csv"
    f.write_text("# comment\nyear,price_rs_per_quintal,bonus_rs_per_quintal,source_url,note\n"
                 "2024,2300,105,u,n\n2025,2369,,u,n\n")
    assert load_floor_series(f) == {2024: 2405.0, 2025: 2369.0}
    g = tmp_path / "kg.csv"
    g.write_text("year,price_rs_per_kg,source_url,note\n2025,3.55,u,n\n")
    assert load_floor_series(g) == {2025: pytest.approx(355.0)}
    paddy = CFG.crops["paddy"]
    assert paddy.price_floor_source == "manual_annual:paddy_msp.csv"
    assert paddy.price_floor[2025] == 2500.0 and paddy.price_floor[2026] == 2600.0   # MSP + TN incentive
    assert paddy.floor_for(date(2026, 8, 31)) == 2500.0          # TN season starts 1 Sep
    assert paddy.floor_for(date(2026, 9, 1)) == 2600.0
    assert paddy.floor_for(date(2030, 1, 1)) == 2600.0           # future: latest known
    assert list(paddy.apply_floor(np.array([2000.0, 3000.0]), date(2027, 1, 1))) == [2600.0, 3000.0]
    assert not CFG.crops["tomato"].has_floor
    cane = CFG.crops["sugarcane"]
    assert cane.has_floor and cane.floor_for() == pytest.approx(365.0)
    # harvest_dist lifts below-floor years; manual (sugarcane FRP) draws never go below FRP
    from farm.analysis import harvest_dist as H
    months = pd.date_range("2018-01-01", "2024-12-31", freq="D")
    df = pd.DataFrame({"date": months, "state": "TN", "district": "Karur", "market": "Karur",
                       "commodity": "paddy", "variety": "", "grade": "", "min_price": 1800.0,
                       "max_price": 2200.0, "modal_price": 2000.0, "arrivals_tonnes": np.nan,
                       "source": "test"})
    mk = [m for m in load_markets(REPO / "config" / "markets.yaml") if m.role == "local"]
    d = H.distribution_any(df, paddy, mk, 8, 1, plant_year=2027)
    assert d.p10 == pytest.approx(2600.0) and d.n_floored == d.n_years > 0
    assert d.price_floor == 2600.0
    dc = H.distribution_any(df, cane, mk, 1, 1)
    assert dc.p10 >= 365.0 - 1e-6
    # no mandi rows at all: paddy is priced AT the floor and stays eligible in the optimiser
    from farm.analysis import simulate as SIM
    empty = df[df.commodity == "none"]
    d0 = H.distribution_any(empty, paddy, mk, 8, 1, plant_year=2027)
    assert d0.median == 2600.0 and "floor" in d0.price_model
    tom = df.assign(commodity="tomato")
    book = SIM.PriceBook(tom, CFG, mk, crops={"paddy": paddy, "tomato": CFG.crops["tomato"]})
    v, n = book.prices(paddy, 8, 1, 2027)
    assert n == len(paddy.price_floor) and np.allclose(v, 2600.0)


def test_paddy_in_catalog_and_eligible_on_clay_plots(tmp_path):
    from typer.testing import CliRunner
    from farm.analysis import simulate as SIM
    from farm.cli import app
    r = CliRunner().invoke(app, ["crops", "--tier", "C"])
    assert r.exit_code == 0 and "paddy" in r.output
    plots = load_plots(REPO / "config" / "plots.yaml")
    clay = [p for p in plots if p.soil == "clay"]
    assert len(clay) == 8
    mk = [m for m in load_markets(REPO / "config" / "markets.yaml") if m.role == "local"]
    days = pd.date_range("2016-01-01", "2025-12-31", freq="D")
    df = pd.DataFrame({"date": days, "state": "TN", "district": "Karur", "market": "Karur",
                       "commodity": "paddy", "variety": "", "grade": "", "min_price": 2000.0,
                       "max_price": 2600.0, "modal_price": 2300.0, "arrivals_tonnes": np.nan,
                       "source": "test"})
    p = SIM.SimParams(start=date(2027, 1, 1), restarts=1, n_draws=200)
    book = SIM.PriceBook(df, CFG, mk, crops={"paddy": CFG.crops["paddy"]})
    opts = SIM.build_options(book, CFG, p)
    assert opts and {o.plant.month for o in opts} <= {8, 9}
    st = SIM._State(plots, p, CFG, {(o.crop, o.plant): SIM.labour_profile(o, p.start, p.horizon_days + 1)
                                    for o in opts})
    assert all(st.feasible(pl, opts[0]) for pl in clay)
    assert not any(st.feasible(pl, opts[0]) for pl in plots if pl.soil == "red")


# ------------------------------------------------------------------ harvest_dist blend path
def _fc_table(crop="tomato", commodity="tomato", origin="2026-10-01", model="gbm_quantile",
              q=(4000.0, 5000.0, 6000.0)):
    o = pd.Timestamp(origin)
    rows = []
    for h in range(1, 10):
        rows.append({"crop": crop, "commodity": commodity, "scope": "local", "kind": "from_origin",
                     "origin": o, "horizon": h, "target_month": o + pd.DateOffset(months=h),
                     "model": model, "reason": "test", "q10": q[0], "q50": q[1], "q90": q[2]})
    return pd.DataFrame(rows)


def test_quantile_sampling():
    u = np.array([0.1, 0.5, 0.9])
    assert np.allclose(quantile_fn(4000, 5000, 6000, u), [4000, 5000, 6000])
    emp = np.array([1000.0, 3000.0, 2000.0])
    rm = rank_mapped(emp, ForecastSource(_fc_table()).pick("tomato", date(2027, 1, 15)))
    assert rm[0] < rm[2] < rm[1]                   # rank order of the years preserved


def test_harvest_dist_blend_path():
    from farm.analysis import harvest_dist as H
    tomato = CFG.crops["tomato"]                    # 115 d, planting months include 11
    mk = [m for m in load_markets(REPO / "config" / "markets.yaml") if m.role == "local"]
    days = pd.date_range("2016-01-01", "2025-12-31", freq="D")
    df = pd.DataFrame({"date": days, "state": "TN", "district": "Karur", "market": "Karur",
                       "commodity": "tomato", "variety": "", "grade": "", "min_price": 800.0,
                       "max_price": 1200.0, "modal_price": 1000.0 + 50 * (days.year - 2016),
                       "arrivals_tonnes": np.nan, "source": "test"})
    fc = ForecastSource(_fc_table())
    m = 11 if 11 in tomato.planting_months else tomato.planting_months[0]
    emp = H.distribution_any(df, tomato, mk, m, 1, plant_year=2026, method="empirical", forecast=fc)
    fco = H.distribution_any(df, tomato, mk, m, 1, plant_year=2026, method="forecast", forecast=fc)
    bl = H.distribution_any(df, tomato, mk, m, 1, plant_year=2026, method="blend", forecast=fc)
    assert emp.price_model == "empirical" and emp.median < 2000
    assert fco.price_model.startswith("forecast") and fco.median == pytest.approx(5000, rel=0.02)
    assert bl.price_model.startswith("blend") and emp.median < bl.median < fco.median
    assert bl.p90 > 4000 and bl.p10 < 2000        # a mixture: both modes present
    # beyond the tested range (plant a year later) -> empirical, and says why
    far = H.distribution_any(df, tomato, mk, m, 1, plant_year=2027, method="blend", forecast=fc)
    assert far.median == pytest.approx(emp.median) and "beyond tested range" in far.price_model
    # climatology selected -> just empirical
    cl = ForecastSource(_fc_table(model="climatology"))
    c = H.distribution_any(df, tomato, mk, m, 1, plant_year=2026, method="blend", forecast=cl)
    assert c.median == pytest.approx(emp.median) and "climatology" in c.price_model
    # no forecast file at all
    nf = H.distribution_any(df, tomato, mk, m, 1, plant_year=2026, method="blend", forecast=None)
    assert nf.median == pytest.approx(emp.median)
    # combine() weights are 50/50
    v, w, lab = combine(np.array([1.0, 2.0]), fc.pick("tomato", date(2027, 1, 15)), "blend")
    assert w is not None and w[:2].sum() == pytest.approx(0.5) and w[2:].sum() == pytest.approx(0.5)
    # the simulator uses the same source: blend shifts the option's mean, records usage
    from farm.analysis import simulate as SIM
    crops = {"tomato": tomato}
    plant = date(2026, m, 1)
    e_book = SIM.PriceBook(df, CFG, mk, crops=crops)
    b_book = SIM.PriceBook(df, CFG, mk, crops=crops, method="blend", forecast=fc)
    oe = SIM.make_option(e_book, tomato, plant, "flood", 1)
    ob = SIM.make_option(b_book, tomato, plant, "flood", 1)
    assert ob.mean > oe.mean and len(ob.margin_per_acre) == 2 * len(oe.margin_per_acre)
    assert b_book.forecast_usage["tomato"]["forecast used"] == 1
    late = SIM.make_option(b_book, tomato, date(2027, m, 1), "flood", 1)
    assert late.mean == pytest.approx(SIM.make_option(e_book, tomato, date(2027, m, 1), "flood", 1).mean)
    assert b_book.forecast_usage["tomato"]["beyond tested range"] == 1
