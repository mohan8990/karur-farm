"""`farm refresh` / `farm status`: ingest profiles, cache policy, end-to-end status file."""

import json
import os
import time
from datetime import date

import pandas as pd
from typer.testing import CliRunner

from conftest import REPO, copy_project
from farm.ingest import ceda as C
from farm.ingest.synth import generate
from farm.pipeline import RefreshOptions, SimOptions, read_status, run_refresh, step_ingest

CFG = C.load_ceda_config(REPO / "config" / "ceda_ids.yaml")


def test_quick_profile_is_core_districts_prices_only(tmp_path):
    paths = copy_project(tmp_path)
    quick = C.plan_profile(CFG, paths, "quick", date(2015, 1, 1), date(2026, 12, 9))
    full = C.plan_profile(CFG, paths, "full", date(2015, 1, 1), date(2026, 12, 9))
    assert {s.endpoint for s in quick} == {"prices"}                  # no arrivals
    daily = [s for s in quick if s.calc == "d"]
    assert {s.district_id for s in daily} == {613, 612, 633, 614, 632, 516}
    assert {s.commodity_key for s in daily if s.district_id == 516} == {"onion"}   # Nashik onion only
    ab = set(C.tier_commodities(paths))
    assert {s.commodity_key for s in daily if s.district_id != 516} <= ab
    assert "paddy" not in ab                                           # tier C
    monthly = [s for s in quick if s.calc == "m"]
    assert {s.commodity_key for s in monthly} == set(C.crop_commodities(paths))
    assert set(quick) <= set(full) and len(full) > 4 * len(quick) > 10_000


def test_cache_policy(tmp_path):
    f = tmp_path / "x.json"
    today = date(2026, 12, 9)
    assert C.needs_fetch(f, date(2020, 12, 31), today)                 # missing
    f.write_text('{"data": []}')
    assert not C.needs_fetch(f, date(2020, 12, 31), today)             # closed chunk
    old = time.time() - 2 * 86400
    os.utime(f, (old, old))
    assert not C.needs_fetch(f, date(2025, 12, 31), today)             # default: 7-day window
    pol = C.CachePolicy(recent_days=C.REFRESH_RECENT_DAYS, max_age_hours=20)
    assert C.needs_fetch(f, date(2025, 12, 31), today, policy=pol)     # CEDA-lag window
    assert not C.needs_fetch(f, date(2024, 12, 31), today, policy=pol)
    assert C.needs_fetch(f, date(2016, 12, 31), today, policy=C.CachePolicy(force=True))


def test_quick_ingest_keeps_rows_from_out_of_scope_cache(tmp_path, fixtures):
    """A quick refresh must not drop Erode rows that an earlier full ingest cached."""
    paths = copy_project(tmp_path)
    rows = json.loads((fixtures / "ceda_prices_onion_dindigul.json").read_text())
    erode = C.CedaRequest("prices", "d", "onion", 23, 33, 610, date(2024, 1, 1), date(2024, 12, 31))
    p = erode.cache_path(paths.raw)
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(rows))
    calls = []

    class Client:
        def post_json(self, url, body):
            calls.append(body)
            hit = body["commodity_id"] == 23 and body["district_id"] == 612 and body["calculation_type"] == "d"
            return rows if hit and url.endswith("/api/prices") else {"data": []}

    opts = RefreshOptions(profile="quick", ingest_start=date(2024, 1, 1), ingest_end=date(2024, 12, 31))
    out = step_ingest(paths, opts, log=lambda m: None, client=Client())
    assert out["status"] == "ok" and out["stats"]["failed"] == 0
    assert not any(b["district_id"] == 610 for b in calls)             # Erode not in quick scope
    assert all(c is not None for c in calls) and calls                 # quick chunks were fetched
    df = pd.read_parquet(paths.parquet / "ceda" / "onion.parquet")
    assert set(df["district"]) == {"Dindigul", "Erode"}
    n = len(calls)
    step_ingest(paths, opts, log=lambda m: None, client=Client())      # closed chunks: all cached
    assert len(calls) == n


def test_refresh_skip_ingest_end_to_end_and_status_cli(tmp_path, monkeypatch):
    paths = copy_project(tmp_path)
    generate(paths, years=4, seed=1)
    opts = RefreshOptions(skip_ingest=True,
                          sim=SimOptions(start=date(2027, 1, 1), restarts=2, draws=300))
    lines = []
    st = run_refresh(paths, opts, log=lines.append)
    assert st["ok"], st
    assert [s["step"] for s in st["steps"]] == ["ingest", "build-db", "seasonality", "backtest",
                                                "forecast", "harvest-dist", "simulate", "report"]
    assert st["steps"][0]["status"] == "skipped"
    assert all(s["status"] == "ok" for s in st["steps"][1:])
    assert st["data_source"] == "synthetic" and st["latest_data_date"]
    assert st["row_counts"]["prices"] > 0 and any("SYNTHETIC" in w for w in st["warnings"])
    assert read_status(paths)["finished_at"] == st["finished_at"]
    for f in ("plan.csv", "plan_summary.json", "harvest_dist.csv", "seasonality_index.csv", "latest.md",
              "forecast_selection.json", "forecast_backtest.md", "forecast_latest.parquet"):
        assert (paths.reports / f).exists(), f
    assert any("[7/8] simulate" in m for m in lines)
    assert st["price_method"] == "blend" and st["forecast"]["origin"]
    assert "## Forecasting" in (paths.reports / "latest.md").read_text()

    from farm.cli import app
    monkeypatch.setenv("KARUR_FARM_ROOT", str(tmp_path))
    r = CliRunner().invoke(app, ["status"])
    assert r.exit_code == 0, r.output
    assert "harvest-dist" in r.output and "SYNTHETIC" in r.output
    r = CliRunner().invoke(app, ["status", "--json"])
    assert json.loads(r.output)["ok"] is True


def test_refresh_ingest_failure_is_a_warning_not_a_crash(tmp_path, monkeypatch):
    paths = copy_project(tmp_path)
    generate(paths, years=3, seed=2)

    def unreachable(url, timeout=10.0, session=None):
        raise C.CedaUnreachable(f"cannot reach {url}")
    monkeypatch.setattr(C, "preflight", unreachable)
    from farm.ingest import weather as W

    def wx_unreachable(url=W.ARCHIVE_URL, timeout=10.0, session=None):
        raise W.WeatherUnreachable(f"cannot reach {url}")
    monkeypatch.setattr(W, "preflight", wx_unreachable)
    st = run_refresh(paths, RefreshOptions(profile="quick", ingest_start=date(2025, 1, 1),
                                           sim=SimOptions(start=date(2027, 1, 1), restarts=1, draws=200)),
                     log=lambda m: None)
    assert st["ok"] and st["steps"][0]["status"] == "error"
    assert any("ingest failed" in w for w in st["warnings"])
    assert st["weather_ingest"]["status"] == "error"                   # weather is optional too
    assert any("weather ingest failed" in w for w in st["warnings"])
