"""Weather history: Open-Meteo parsing, chunks/cache, monthly aggregation + anomalies,
weather features (no look-ahead), IMD outlook lookup, the UI advisory rules."""

from __future__ import annotations

import json
import os
import time
from datetime import date

import numpy as np
import pandas as pd
import pytest

from conftest import REPO, copy_project
from farm.forecast.features import (WEATHER_FEATURES, WeatherInputs, build_rows, numeric_features,
                                    weather_point_features)
from farm.forecast.outlook import OutlookError, load_outlooks, outlook_at, outlook_codes
from farm.ingest import weather as W
from farm.ui import helpers as U


def load(fixtures, name):
    return json.loads((fixtures / name).read_text())


# ------------------------------------------------------------------ parsing
def test_parse_archive_fixture_and_errors(fixtures):
    d = W.parse_daily(load(fixtures, "openmeteo_archive_farm.json"))
    assert list(d.columns) == ["date", "rain_mm", "tmax", "tmin", "et0"]
    assert len(d) == 9 and d["date"].iloc[0] == pd.Timestamp("2024-12-28")
    assert d["rain_mm"].iloc[2] == pytest.approx(12.4) and np.isnan(d["rain_mm"].iloc[-1])   # null -> NaN
    with pytest.raises(W.WeatherError, match="out of allowed range"):
        W.parse_daily(load(fixtures, "openmeteo_error.json"))
    with pytest.raises(W.WeatherError):
        W.parse_daily({"daily": {"time": ["2025-01-01"], "precipitation_sum": [1, 2]}})
    with pytest.raises(W.WeatherError):
        W.parse_daily({"hourly": {}})
    # trailing all-null days (ERA5 not yet available) are trimmed; overlaps keep the later chunk
    a = d.iloc[:5].copy()
    b = d.iloc[3:].copy()
    b.loc[b.index[0], "rain_mm"] = 99.0
    c = W.combine_chunks([a, b])
    assert c["date"].max() == pd.Timestamp("2025-01-03") and len(c) == 7
    assert c.loc[c["date"] == pd.Timestamp("2024-12-31"), "rain_mm"].item() == 99.0
    fc = W.parse_daily(load(fixtures, "openmeteo_forecast_farm.json"), W.FORECAST_VARS)
    assert {"rain_prob", "wind_max"} <= set(fc.columns) and len(fc) == 16


def test_archive_chunks_cache_policy_and_urls(tmp_path):
    ch = W.archive_chunks(date(1990, 1, 1), date(2026, 12, 10))
    assert ch[0] == (date(1990, 1, 1), date(1999, 12, 31))
    assert ch[-2] == (date(2020, 1, 1), date(2025, 12, 31))          # last decade, closed years
    assert ch[-1] == (date(2026, 1, 1), date(2026, 12, 10))          # current year: the only open chunk
    assert len(ch) == 5
    p = W.WeatherPoint("farm", "Farm", 10.6467, 77.8287)
    url = W.archive_url(p, date(1990, 1, 1), date(1999, 12, 31))
    assert url.startswith(W.ARCHIVE_URL) and "latitude=10.6467" in url and "timezone=Asia%2FKolkata" in url
    assert "et0_fao_evapotranspiration" in url
    f = tmp_path / "c.json"
    today = date(2026, 12, 10)
    assert W.needs_fetch(f, date(1999, 12, 31), today)                       # missing
    f.write_text("{}")
    assert not W.needs_fetch(f, date(1999, 12, 31), today)                   # closed decade
    now = time.time()
    assert not W.needs_fetch(f, today, today, now=now)                       # open but fresh
    assert W.needs_fetch(f, today, today, now=now + 21 * 3600)               # open and > 20 h old
    assert W.needs_fetch(f, date(1999, 12, 31), today, force=True)


# ------------------------------------------------------------------ aggregation + anomalies
def _daily(start="1991-01-01", end="2021-01-15", seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, end, freq="D")
    rain = np.where(dates.month == 11, 5.0, 1.0)                    # Nov: 150 mm, Dec: 31 mm
    return pd.DataFrame({"date": dates, "rain_mm": rain, "tmax": 30 + rng.normal(0, 0.01, len(dates)),
                         "tmin": 20.0, "et0": 4.0})


def test_monthly_aggregate_and_anomalies():
    d = _daily()
    m = W.monthly_aggregate(d, "farm", rainy_day_mm=2.5)
    nov = m[m["month"] == pd.Timestamp("2000-11-01")].iloc[0]
    assert nov["rain_mm"] == pytest.approx(150.0) and nov["rain_days"] == 30 and nov["complete"]
    assert m[m["month"] == pd.Timestamp("2000-12-01")].iloc[0]["rain_days"] == 0       # 1 mm < 2.5
    last = m.iloc[-1]
    assert last["month"] == pd.Timestamp("2021-01-01") and not last["complete"] and last["n_days"] == 15
    a = W.add_anomalies(m, (1991, 2020))
    nov = a[a["month"] == pd.Timestamp("2000-11-01")].iloc[0]
    assert nov["rain_normal"] == pytest.approx(150.0) and nov["normal_years"] == 30
    assert nov["rain_anom"] == pytest.approx(0.0) and abs(nov["tmax_anom"]) < 0.05
    assert np.isnan(a.iloc[-1]["rain_anom"])                          # incomplete month: no anomaly
    # a dry November -> rain_anom = log((rain + 1)/(normal + 1))
    d2 = d.copy()
    d2.loc[(d2["date"].dt.year == 2005) & (d2["date"].dt.month == 11), "rain_mm"] = 1.0
    a2 = W.add_anomalies(W.monthly_aggregate(d2, "farm"), (1991, 2020))
    r = a2[a2["month"] == pd.Timestamp("2005-11-01")].iloc[0]
    assert r["rain_anom"] == pytest.approx(np.log(31 / (r["rain_normal"] + 1)))
    # a missing day makes the month incomplete
    d3 = d[d["date"] != pd.Timestamp("2010-03-05")]
    a3 = W.add_anomalies(W.monthly_aggregate(d3, "farm"))
    assert not a3[a3["month"] == pd.Timestamp("2010-03-01")]["complete"].item()


def test_run_weather_ingest_fake_client_incremental(tmp_path, fixtures):
    paths = copy_project(tmp_path)
    calls = []

    class Client:
        def get_json(self, url, params):
            calls.append(params)
            s, e = pd.Timestamp(params["start_date"]), pd.Timestamp(params["end_date"])
            days = pd.date_range(s, e, freq="D")
            n = len(days)
            return {"daily": {"time": [x.strftime("%Y-%m-%d") for x in days],
                              "precipitation_sum": [2.0] * n, "temperature_2m_max": [31.0] * n,
                              "temperature_2m_min": [21.0] * n, "et0_fao_evapotranspiration": [4.5] * n}}
    today = date(2026, 12, 10)
    s = W.run_weather_ingest(paths, today=today, client=Client(), points=["farm", "nashik"])
    assert s["fetched"] == 10 and s["failed"] == 0 and len(calls) == 10      # 2 points x 5 chunks
    farm = pd.read_parquet(paths.parquet / "weather" / "farm.parquet")
    assert farm["date"].min() == pd.Timestamp("1990-01-01") and farm["date"].max() == pd.Timestamp(today)
    m = pd.read_parquet(paths.parquet / "weather" / "monthly.parquet")
    assert set(m["point"]) == {"farm", "nashik"} and (m["source"] == "open-meteo").all()
    assert not m[m["month"] == pd.Timestamp("2026-12-01")]["complete"].any()      # partial month
    # second run: closed decades cached, the fresh current-year chunk too -> no requests
    W.run_weather_ingest(paths, today=today, client=Client(), points=["farm", "nashik"])
    assert len(calls) == 10
    # make the current-year cache old -> only those 2 chunks are fetched again
    for p in (paths.raw / "weather" / "archive").rglob("20260101_*.json"):
        old = time.time() - 2 * 86400
        os.utime(p, (old, old))
    W.run_weather_ingest(paths, today=today, client=Client(), points=["farm", "nashik"])
    assert len(calls) == 12 and all(c["start_date"] == "2026-01-01" for c in calls[10:])
    # weather Parquet is not read as prices by build-db
    from farm.db import parquet_sources
    assert "weather" not in parquet_sources(paths)
    lm, src = W.load_monthly(paths)
    assert src == "real" and len(lm) == len(m)


# ------------------------------------------------------------------ features: no look-ahead
def _monthly_weather(points=("farm", "dindigul", "nashik"), start="2014-01-01", end="2023-12-01", seed=1):
    rng = np.random.default_rng(seed)
    months = pd.date_range(start, end, freq="MS")
    rows = []
    for p in points:
        rain = rng.gamma(2.0, 30.0, len(months))
        normal = np.full(len(months), 60.0)
        rows.append(pd.DataFrame({
            "point": p, "month": months, "complete": True, "rain_mm": rain, "rain_normal": normal,
            "rain_anom": np.log((rain + 1) / (normal + 1)), "tmax_anom": rng.normal(0, 1, len(months)),
            "et0_sum": rng.normal(120, 10, len(months)), "et0_normal": 120.0}))
    return pd.concat(rows, ignore_index=True)


def _wx(monthly, outlook=None):
    def pfs(scope):
        return "dindigul" if scope == "district:Dindigul" else "farm"
    return WeatherInputs(monthly, pfs, "nashik", outlook, "test")


def _panel(commodities=("onion", "tomato"), scopes=("local", "district:Dindigul", "state:TN")):
    months = pd.date_range("2016-01-01", "2023-12-01", freq="MS")
    rng = np.random.default_rng(3)
    return pd.concat([pd.DataFrame({"commodity": c, "scope": s, "month": months,
                                    "price": np.exp(7 + rng.normal(0, 0.1, len(months))),
                                    "arrivals": np.nan}) for c in commodities for s in scopes],
                     ignore_index=True)


def test_weather_features_definitions_and_no_lookahead():
    mw = _monthly_weather()
    wf = weather_point_features(mw).set_index(["point", "origin"])
    f = mw[mw["point"] == "farm"].set_index("month")

    def pooled(months):
        return np.log((f.loc[months, "rain_mm"].sum() + 1) / (f.loc[months, "rain_normal"].sum() + 1))
    t = pd.Timestamp("2020-11-01")
    r = wf.loc[("farm", t)]
    assert r["rain_anom_1"] == pytest.approx(f.loc[t, "rain_anom"])
    assert r["rain_anom_3"] == pytest.approx(pooled(pd.date_range("2020-09-01", t, freq="MS")))
    # November: the last COMPLETED NE monsoon is the previous year's Oct-Dec
    assert r["ne_anom_last"] == pytest.approx(pooled(pd.date_range("2019-10-01", "2019-12-01", freq="MS")))
    # ... in December it is this year's; SW monsoon completes in September
    assert wf.loc[("farm", pd.Timestamp("2020-12-01")), "ne_anom_last"] == pytest.approx(
        pooled(pd.date_range("2020-10-01", "2020-12-01", freq="MS")))
    assert wf.loc[("farm", pd.Timestamp("2020-08-01")), "swm_anom_last"] == pytest.approx(
        pooled(pd.date_range("2019-06-01", "2019-09-01", freq="MS")))
    assert wf.loc[("farm", pd.Timestamp("2020-09-01")), "swm_anom_last"] == pytest.approx(
        pooled(pd.date_range("2020-06-01", "2020-09-01", freq="MS")))
    assert r["tmax_anom_1"] == pytest.approx(f.loc[t, "tmax_anom"])
    # rows: scope -> point mapping; Nashik rain for onion only; NaN without weather
    panel = _panel()
    rows = build_rows(panel, None, (1, 3), weather=_wx(mw))
    o = rows[(rows.origin == t) & (rows.h == 3)].set_index(["commodity", "scope"])
    assert o.loc[("onion", "district:Dindigul"), "rain_anom_1"] == pytest.approx(wf.loc[("dindigul", t), "rain_anom_1"])
    assert o.loc[("onion", "state:TN"), "rain_anom_1"] == pytest.approx(wf.loc[("farm", t), "rain_anom_1"])
    assert o.loc[("onion", "local"), "bench_rain_anom_3"] == pytest.approx(wf.loc[("nashik", t), "rain_anom_3"])
    assert o.loc[("tomato", "local")][["bench_rain_anom_3"]].isna().all()
    bare = build_rows(panel, None, (1,))
    assert bare[WEATHER_FEATURES].isna().all().all()
    # NO LOOK-AHEAD: changing any weather after the origin month changes no feature at the origin
    mw2 = mw.copy()
    fut = mw2["month"] > t
    mw2.loc[fut, "rain_mm"] *= 5
    mw2.loc[fut, "rain_anom"] += 3
    mw2.loc[fut, "tmax_anom"] += 4
    mw2.loc[fut, "et0_sum"] *= 2
    rows2 = build_rows(panel, None, (1, 3), weather=_wx(mw2))
    k = ["commodity", "scope", "origin", "h"]
    a = rows[rows.origin <= t].set_index(k)[WEATHER_FEATURES].sort_index()
    b = rows2[rows2.origin <= t].set_index(k)[WEATHER_FEATURES].sort_index()
    pd.testing.assert_frame_equal(a, b)
    later = rows[rows.origin > t].set_index(k)["rain_anom_1"].sort_index()
    assert not np.allclose(later, rows2[rows2.origin > t].set_index(k)["rain_anom_1"].sort_index())
    # an incomplete month gives NaN for every window that includes it
    mw3 = mw.copy()
    mw3.loc[(mw3["point"] == "farm") & (mw3["month"] == pd.Timestamp("2020-10-01")), "complete"] = False
    w3 = weather_point_features(mw3).set_index(["point", "origin"])
    assert np.isnan(w3.loc[("farm", pd.Timestamp("2020-11-01")), "rain_anom_3"])
    assert np.isnan(w3.loc[("farm", pd.Timestamp("2020-12-01")), "ne_anom_last"])
    assert not np.isnan(w3.loc[("farm", pd.Timestamp("2021-01-01")), "rain_anom_1"])
    # feature sets
    assert set(WEATHER_FEATURES) <= set(numeric_features(True))
    assert not set(WEATHER_FEATURES) & set(numeric_features(False))


# ------------------------------------------------------------------ IMD outlooks
def test_outlook_file_and_lookup(tmp_path):
    o = load_outlooks(REPO / "config" / "outlook.yaml")
    assert set(o["season"]) == {"ne_monsoon", "sw_monsoon"}
    for s in ("ne_monsoon", "sw_monsoon"):
        assert set(o[o.season == s]["year"]) == set(range(2016, 2027)), s
    assert o["source_url"].str.startswith("http").all()
    assert (o["issued"] <= o["season_end"]).all()
    # 2024: SW forecast (above) in force until 30 Sep; NE forecast issued 1 Oct (above)
    assert outlook_at(o, "2024-09-30")["season"] == "sw_monsoon"
    assert outlook_at(o, "2024-10-01")["season"] == "ne_monsoon"
    assert outlook_at(o, "2024-12-31")["category"] == "above"
    assert outlook_at(o, "2025-01-31") is None                   # NE over, SW not issued yet
    assert outlook_at(o, "2025-04-14") is None
    assert outlook_at(o, "2025-04-15")["year"] == 2025
    assert outlook_at(o, "2026-05-01")["category"] == "below"    # SW 2026 below normal
    # feature: evaluated on the LAST day of the origin month (leak-safe)
    codes = outlook_codes(o, pd.to_datetime(["2020-10-01", "2020-12-01", "2021-02-01", "2026-04-01",
                                             "2024-09-01"]))
    assert codes[0] == -1.0 and codes[1] == -1.0 and np.isnan(codes[2]) and codes[3] == -1.0
    assert codes[4] == 1.0                                       # Sep 2024: SW 2024 'above' still in force
    # an outlook is never used before it was issued
    f = tmp_path / "o.yaml"
    f.write_text("outlooks:\n  - {issued: 2030-10-15, season: ne_monsoon, year: 2030, category: above}\n")
    oo = load_outlooks(f)
    assert outlook_at(oo, "2030-10-14") is None and outlook_at(oo, "2030-10-15")["code"] == 1.0
    assert np.isnan(outlook_codes(oo, [pd.Timestamp("2030-09-01")])[0])
    assert outlook_codes(oo, [pd.Timestamp("2030-10-01")])[0] == 1.0
    f.write_text("outlooks:\n  - {issued: 2030-10-15, season: ne_monsoon, year: 2030, category: wet}\n")
    with pytest.raises(OutlookError):
        load_outlooks(f)
    f.write_text("outlooks:\n  - {issued: 2031-01-15, season: ne_monsoon, year: 2030, category: above}\n")
    with pytest.raises(OutlookError):
        load_outlooks(f)
    # outlook_cat flows into the rows
    rows = build_rows(_panel(("onion",), ("local",)), None, (1,), weather=_wx(None, o))
    r = rows.set_index("origin")["outlook_cat"]
    assert r[pd.Timestamp("2020-11-01")] == -1.0 and np.isnan(r[pd.Timestamp("2021-01-01")])


# ------------------------------------------------------------------ UI advisory + rain vs normal
def test_field_advisory_rules(fixtures):
    fc = W.parse_daily(load(fixtures, "openmeteo_forecast_farm.json"), W.FORECAST_VARS)
    adv = {a["rule"]: a for a in U.field_advisory(fc)}
    assert set(adv) == {"heavy_rain", "dry_spell", "heat", "wind"}
    assert "26 mm" in adv["heavy_rain"]["message"] and "hold transplanting/sowing and spraying" in adv["heavy_rain"]["message"]
    assert "6 dry days" in adv["dry_spell"]["message"] and "~34 mm deficit" in adv["dry_spell"]["message"]
    assert "16 Dec" in adv["heat"]["message"] and "tomato/chilli" in adv["heat"]["message"]
    assert "17 Dec" in adv["wind"]["message"]
    calm = fc.assign(rain_mm=3.0, tmax=30.0, et0=4.0, wind_max=10.0)
    a = U.field_advisory(calm)
    assert [x["rule"] for x in a] == ["none"]
    # dry spell with low ET0 -> no irrigation rule; < 20 mm in 3 days -> no hold
    mild = fc.assign(et0=3.0, rain_mm=fc["rain_mm"].where(fc.index > 2, 1.0))
    rules = {x["rule"] for x in U.field_advisory(mild)}
    assert "dry_spell" not in rules and "heavy_rain" not in rules
    assert U.field_advisory(pd.DataFrame()) == []


def test_rain_vs_normal_and_season_line():
    d = _daily(start="1991-01-01", end="2021-12-31")
    m = W.add_anomalies(W.monthly_aggregate(d, "farm"))
    rv = U.rain_vs_normal(d, m, "farm", days=90)
    assert len(rv) == 90 and rv["date"].max() == pd.Timestamp("2021-12-31")
    assert rv["cum_rain"].iloc[-1] == pytest.approx(rv["cum_normal"].iloc[-1], rel=1e-6)   # exactly normal
    s = U.season_anomaly(d, m, "farm", end=date(2021, 11, 30))
    assert s["season"].startswith("NE monsoon") and s["start"] == date(2021, 10, 1)
    assert s["rain_mm"] == pytest.approx(31 + 150) and abs(s["pct"]) < 1e-9
    line = U.season_line(s, "synthetic")
    assert "SYNTHETIC" in line and "0% above normal" in line
    assert "no weather history" in U.season_line(None, "none")


def test_synthetic_weather_and_invented_coupling(tmp_path):
    from farm.ingest.synth import coupling_bump, generate_weather
    paths = copy_project(tmp_path)
    r = generate_weather(paths, end=date(2020, 12, 31), seed=5)
    m = r["monthly"]
    assert set(m["point"]) == {p.key for p in W.load_weather_config(paths.config / "weather_points.yaml").points}
    assert (m["source"] == "synthetic").all() and m["complete"].all()
    farm = m[m.point == "farm"]
    clim = farm.groupby(farm["month"].dt.month)["rain_mm"].mean()
    assert clim[10] + clim[11] > clim[7] + clim[8]                    # NE monsoon is the main season
    nk = m[m.point == "nashik"]
    assert nk.groupby(nk["month"].dt.month)["rain_mm"].mean().idxmax() in (6, 7, 8, 9)
    assert min(r["ne_ratio"].values()) < 0.6                          # some failed NE monsoons
    lm, src = W.load_monthly(paths)
    assert src == "synthetic"
    from farm.db import parquet_sources
    assert all("weather" not in f for fs in parquet_sources(paths).values() for f in fs)
    # the INVENTED coupling: a failed NE monsoon in Y lifts Feb-Apr of Y+1, peaking mid-March
    dates = pd.date_range("2016-01-01", "2017-12-31")
    b = pd.Series(coupling_bump(dates, {2016: 0.3}), index=dates)
    assert b.idxmax() == pd.Timestamp("2017-03-15") and b.max() == pytest.approx(0.42)
    assert b["2017-01-01":"2017-01-10"].max() < 0.1 and b["2016"].max() < 0.05      # Gaussian tails only


def test_backtest_weather_comparison_and_report(tmp_path):
    from farm.forecast.backtest import BacktestConfig, backtest_markdown, run_backtest, weather_headline, write_reports
    mw = _monthly_weather(start="2015-01-01", end="2023-12-01")
    panel = _panel(("onion", "tomato"), ("local", "state:TN"))
    cfg = BacktestConfig(max_train_rows=4000, min_origins=6)
    res = run_backtest(panel, None, cfg, weather=_wx(mw))
    c = res.weather_comparison
    assert not c.empty and set(c["model"]) == {"gbm_quantile", "ridge"}
    assert {"all"} <= set(c["slice"]) and "ALL" in set(c["commodity"])
    assert res.weather_coverage == pytest.approx(1.0)
    allr = c[(c.slice == "all") & (c.commodity == "ALL")]
    assert (allr["change"] == allr["pinball_weather"] / allr["pinball_no_weather"] - 1).all()
    hl = weather_headline(c, {"onion": "vegetable", "tomato": "vegetable"})
    assert hl[0].startswith("All commodities pooled") and any("at horizon" in h for h in hl)
    md = backtest_markdown(res, synthetic=True)
    assert "## Weather features: with vs without" in md and "INVENTED" in md
    files = write_reports(res, tmp_path, synthetic=True)
    assert (tmp_path / "forecast_weather_comparison.parquet").exists()
    sel = json.loads((tmp_path / "forecast_selection.json").read_text())
    assert sel["config"]["use_weather"] is True and sel["weather"]["headline"]
    # --no-weather: selection without the weather block, comparison still reported the same way
    res2 = run_backtest(panel, None, BacktestConfig(max_train_rows=4000, min_origins=6, use_weather=False),
                        weather=_wx(mw))
    c2 = res2.weather_comparison.set_index(["slice", "commodity", "horizon", "model"]).sort_index()
    c1 = c.set_index(["slice", "commodity", "horizon", "model"]).sort_index()
    pd.testing.assert_series_equal(c1["pinball_weather"], c2["pinball_weather"], rtol=1e-9)
    # no weather on disk -> no comparison, a clear note
    res3 = run_backtest(panel, None, cfg)
    assert res3.weather_comparison.empty and "No comparison" in backtest_markdown(res3)
    assert len(files) == 4
