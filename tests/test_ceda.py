"""CEDA mirror ingest: planning, chunking, 500-row cap, caching, normalisation, build-db merge."""

import json
import logging
from datetime import date

import pandas as pd
import pytest
import yaml
from typer.testing import CliRunner

from conftest import REPO, copy_project
from farm.config import load_crops
from farm.db import build_db, load_prices
from farm.ingest import ceda as C

CFG = C.load_ceda_config(REPO / "config" / "ceda_ids.yaml")


def load(fixtures, name):
    return json.loads((fixtures / name).read_text())


class FakeClient:
    """Answers POSTs from a function of the request body; records every call."""

    def __init__(self, fn):
        self.fn = fn
        self.calls: list[tuple[str, dict]] = []

    def post_json(self, url, body):
        self.calls.append((url, body))
        return self.fn(url, body)


def spec(**kw):
    base = dict(endpoint="prices", calc="d", commodity_key="onion", commodity_id=23, state_id=33,
                district_id=612, start=date(2024, 1, 1), end=date(2024, 12, 31))
    return C.CedaRequest(**{**base, **kw})


# --------------------------------------------------------------------------
# config & planning
# --------------------------------------------------------------------------


def test_every_mandi_crop_has_a_ceda_id():
    cfg = load_crops(REPO / "config" / "crops.yaml")
    for key, c in cfg.crops.items():
        if c.price_source == "agmarknet":
            assert c.commodity in CFG.commodities, f"{key}: {c.commodity} missing in ceda_ids.yaml"
    assert CFG.commodities["bhindi"] == [85, 155]
    assert CFG.commodities["marigold_loose"] == [405, 235]
    assert set(CFG.commodities["green_chilli"] + CFG.commodities["dry_chillies"]) == {87, 132, 491}
    assert CFG.supplementary["kalihari"]["ids"] == [456] and 0 in CFG.supplementary["kalihari"]["state_ids"]
    want = {613, 612, 633, 614, 632, 610, 615, 609, 608, 623, 516, 572, 562}
    assert {d.district_id for d in CFG.districts} == want
    assert CFG.state_code(33) == "TN" and CFG.state_code(29) == "KK"


def test_year_chunks():
    assert C.year_chunks(date(2015, 6, 1), date(2017, 2, 1)) == [
        (date(2015, 6, 1), date(2015, 12, 31)), (date(2016, 1, 1), date(2016, 12, 31)),
        (date(2017, 1, 1), date(2017, 2, 1))]
    assert C.year_chunks(date(2006, 1, 1), date(2025, 12, 31), 5)[-1] == (date(2021, 1, 1), date(2025, 12, 31))
    assert len(C.year_chunks(date(2006, 1, 1), date(2025, 12, 31), 5)) == 4


def test_plan_requests():
    keys = ["onion", "bhindi", "tomato"]
    specs = C.plan_requests(CFG, keys, date(2023, 3, 1), date(2024, 12, 31), monthly=True)
    daily = [s for s in specs if s.calc == "d"]
    # local+regional TN districts (10) x (onion 1 + bhindi 2 + tomato 1 ids) x 2 endpoints x 2 years
    tn = [s for s in daily if s.state_id == 33 and s.district_id]
    assert len(tn) == 10 * 4 * 2 * 2
    # benchmark districts: onion only
    bench = [s for s in daily if s.state_id in (27, 29)]
    assert {s.commodity_key for s in bench} == {"onion"} and len(bench) == 3 * 2 * 2
    # supplementary kalihari at state level incl. all-India (state_id 0)
    kal = [s for s in daily if s.commodity_key == "kalihari"]
    assert {(s.state_id, s.district_id) for s in kal} == {(0, 0), (23, 0), (33, 0)}
    # monthly long history: state-level from 2006 in 5-year chunks
    mon = [s for s in specs if s.calc == "m"]
    assert mon and all(s.district_id == 0 for s in mon)
    assert min(s.start for s in mon) == date(2006, 1, 1)
    assert {s.state_id for s in mon} == {33, 27}
    # filters
    only = C.plan_requests(CFG, keys, date(2024, 1, 1), date(2024, 12, 31), commodities=["onion"],
                           arrivals=False, monthly=False, supplementary=False)
    assert {s.endpoint for s in only} == {"prices"} and {s.commodity_key for s in only} == {"onion"}
    assert len(only) == 13
    assert only[0].body() == {"state_id": 33, "commodity_id": 23, "district_id": 613,
                              "calculation_type": "d", "start_date": "2024-01-01",
                              "end_date": "2024-12-31"}


# --------------------------------------------------------------------------
# normalisation
# --------------------------------------------------------------------------


def test_normalise_rows(fixtures):
    p = load(fixtures, "ceda_prices_onion_dindigul.json")["data"]
    q = load(fixtures, "ceda_quantities_onion_dindigul.json")["data"]
    df = C.normalise_rows(p, q, spec(), CFG)
    assert len(df) == 3                                  # duplicate and zero-modal rows dropped
    assert set(df["market"]) == {"Dindigul (all markets)"} and set(df["district"]) == {"Dindigul"}
    assert set(df["state"]) == {"TN"} and set(df["commodity"]) == {"onion"}
    assert set(df["variety"]) == {""} and set(df["grade"]) == {"ceda:23"} and set(df["source"]) == {"ceda"}
    r = df.set_index("date")
    assert r.loc[pd.Timestamp("2024-01-03"), "arrivals_tonnes"] == 2.56
    assert pd.isna(r.loc[pd.Timestamp("2024-01-02"), "arrivals_tonnes"])
    assert r.loc[pd.Timestamp("2024-01-01"), "modal_price"] == 2950.5
    assert r.loc[pd.Timestamp("2024-01-01"), "min_price"] == 2800  # inverted min/max repaired
    from farm.schema import COLUMNS
    assert list(df.columns) == COLUMNS


def test_normalise_monthly_state(fixtures):
    p = load(fixtures, "ceda_prices_onion_tn_monthly.json")["data"]
    df = C.normalise_rows(p, [], spec(calc="m", district_id=0, start=date(2021, 1, 1)), CFG)
    assert list(df["date"]) == [pd.Timestamp("2025-09-01"), pd.Timestamp("2025-10-01")]
    assert set(df["market"]) == {"Tamil Nadu (all markets)"} and set(df["district"]) == {""}
    assert C.normalise_rows([], [], spec(), CFG).empty


# --------------------------------------------------------------------------
# fetching: cache, 500-row cap, retries
# --------------------------------------------------------------------------


def rows_between(s: date, e: date, n: int | None = None):
    days = pd.date_range(s, e, freq="D")
    if n is not None:
        days = days[:n]
    return [{"t": d.strftime("%Y-%m-%d"), "cmdty": "Onion", "state_id": 33, "district_id": 612,
             "district": "Dindigul", "p_min": 1, "p_max": 3, "p_modal": 2} for d in days]


def test_fetch_caches_and_is_idempotent(tmp_path, fixtures):
    payload = load(fixtures, "ceda_prices_onion_dindigul.json")
    client = FakeClient(lambda url, body: payload)
    st = C.FetchStats()
    s = spec()
    rows = C.fetch(s, CFG, tmp_path, client, st, today=date(2026, 12, 9))
    assert len(rows) == 5 and st.fetched == 1 and len(client.calls) == 1
    assert client.calls[0][0] == CFG.base_url + "/api/prices" and client.calls[0][1] == s.body()
    assert s.cache_path(tmp_path).exists()
    rows2 = C.fetch(s, CFG, tmp_path, client, st, today=date(2026, 12, 9))
    assert rows2 == rows and st.cached == 1 and len(client.calls) == 1   # served from cache
    # parse-only path: no client at all, cache still works
    assert C.fetch(s, CFG, tmp_path, None, st, today=date(2026, 12, 9)) == rows


def test_500_row_chunk_warns_and_splits(tmp_path, caplog):
    def answer(url, body):
        s, e = date.fromisoformat(body["start_date"]), date.fromisoformat(body["end_date"])
        n = (e - s).days + 1
        return {"data": rows_between(s, e, C.ROW_CAP if n > 200 else None)}
    client = FakeClient(answer)
    st = C.FetchStats()
    with caplog.at_level(logging.WARNING, logger="farm.ingest.ceda"):
        rows = C.fetch(spec(start=date(2023, 1, 1), end=date(2024, 12, 31)), CFG, tmp_path,
                       client, st, today=date(2026, 12, 9))
    assert any("exactly 500 rows" in r.message for r in caplog.records)
    assert st.split >= 1 and st.capped_chunks
    assert len(client.calls) > 1
    got = sorted({r["t"] for r in rows})
    assert got[0] == "2023-01-01" and got[-1] == "2024-12-31" and len(got) == 731


def test_client_retries_then_gives_up():
    import requests

    class Resp:
        def __init__(self, code, payload=None):
            self.status_code, self._p = code, payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(str(self.status_code))

        def json(self):
            return self._p

    class Sess:
        headers: dict = {}

        def __init__(self, seq):
            self.seq = list(seq)

        def post(self, url, json=None, timeout=None):
            return self.seq.pop(0)

    slept = []
    c = C.CedaClient(sleep_s=0, retries=2, backoff_s=1, session=Sess([Resp(503), Resp(200, {"data": []})]),
                     sleeper=slept.append)
    assert c.post_json("u", {}) == {"data": []} and 1 in slept
    c = C.CedaClient(sleep_s=0, retries=1, backoff_s=1, session=Sess([Resp(500), Resp(200, {"oops": 1})]),
                     sleeper=slept.append)
    with pytest.raises(RuntimeError):
        c.post_json("u", {})


# --------------------------------------------------------------------------
# end-to-end ingest (fake client) + build-db merge preference
# --------------------------------------------------------------------------


def fake_api(fixtures):
    prices = load(fixtures, "ceda_prices_onion_dindigul.json")
    qty = load(fixtures, "ceda_quantities_onion_dindigul.json")

    def answer(url, body):
        if body["commodity_id"] != 23 or body["district_id"] != 612 or body["start_date"] > "2024-12-31" \
                or body["end_date"] < "2024-01-01":
            return {"data": []}
        return qty if url.endswith("/api/quantities") else prices
    return answer


def test_run_ingest_and_build_db_prefers_per_market_rows(tmp_path, fixtures):
    paths = copy_project(tmp_path)
    client = FakeClient(fake_api(fixtures))
    summary = C.run_ingest(paths, date(2024, 1, 1), date(2024, 12, 31), commodities=["onion"],
                           monthly=False, client=client, today=date(2026, 12, 9))
    assert summary["rows"] == {"onion": 3}
    out = pd.read_parquet(paths.parquet / "ceda" / "onion.parquet")
    assert set(out["market"]) == {"Dindigul (all markets)"}
    n_calls = len(client.calls)
    C.run_ingest(paths, date(2024, 1, 1), date(2024, 12, 31), commodities=["onion"], monthly=False,
                 client=client, today=date(2026, 12, 9))
    assert len(client.calls) == n_calls                       # second run fully cached
    # a hand-downloaded Agmarknet 2.0 export with a per-market row for 2024-01-02 in Dindigul
    csv_dir = paths.parquet / "csv_import"
    csv_dir.mkdir(parents=True)
    pd.DataFrame([dict(date=pd.Timestamp("2024-01-02"), state="TN", district="Dindigul",
                       market="Oddanchatram", commodity="onion", variety="Small", grade="FAQ",
                       min_price=2800.0, max_price=3600.0, modal_price=3300.0,
                       arrivals_tonnes=None, source="agmarknet_export")]).to_parquet(
        csv_dir / "export.parquet", index=False)
    info = build_db(paths)
    assert info["ceda_aggregates_replaced"] == 1
    df = load_prices(paths).df
    days = df.groupby("date")["market"].apply(set).to_dict()
    assert days[pd.Timestamp("2024-01-02")] == {"Oddanchatram"}      # CEDA aggregate dropped
    assert days[pd.Timestamp("2024-01-03")] == {"Dindigul (all markets)"}
    assert "synthetic" not in info["by_source"]


def test_monthly_history_table(tmp_path, fixtures):
    paths = copy_project(tmp_path)
    monthly = load(fixtures, "ceda_prices_onion_tn_monthly.json")
    daily = load(fixtures, "ceda_prices_onion_dindigul.json")

    def answer(url, body):
        if url.endswith("/api/quantities"):
            return {"data": []}
        if body["calculation_type"] == "m" and body["state_id"] == 33 and body["end_date"] >= "2025-01-01":
            return monthly
        if body["calculation_type"] == "d" and body["district_id"] == 612 and body["start_date"] == "2024-01-01":
            return daily
        return {"data": []}
    s = C.run_ingest(paths, date(2024, 1, 1), date(2025, 12, 31), commodities=["onion"],
                     client=FakeClient(answer), today=date(2026, 12, 9))
    assert s["rows_monthly"] == {"onion": 2}
    info = build_db(paths)
    assert info["monthly_files"] == 1
    import duckdb
    con = duckdb.connect(str(paths.duckdb), read_only=True)
    n, lo = con.execute("SELECT count(*), min(month) FROM prices_monthly").fetchone()
    con.close()
    assert n == 2 and str(lo) == "2025-09-01"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def test_cli_dry_run_prints_plan_without_network(tmp_path, monkeypatch):
    from farm.cli import app
    copy_project(tmp_path)
    monkeypatch.setenv("KARUR_FARM_ROOT", str(tmp_path))

    def boom(*a, **k):
        raise AssertionError("no network in dry-run")
    monkeypatch.setattr(C.CedaClient, "post_json", boom)
    r = CliRunner().invoke(app, ["ingest", "--dry-run", "-c", "onion", "--start", "2024-01-01",
                                 "--end", "2024-12-31", "--no-monthly"])
    assert r.exit_code == 0, r.output
    assert "CEDA plan:" in r.output and "prices/d" in r.output and "quantities/d" in r.output
    assert "/api/prices" in r.output and '"commodity_id": 23' in r.output


def test_cli_agmarknet_source_explains_captcha(tmp_path, monkeypatch):
    from farm.cli import app
    copy_project(tmp_path)
    monkeypatch.setenv("KARUR_FARM_ROOT", str(tmp_path))
    r = CliRunner().invoke(app, ["ingest", "--source", "agmarknet"])
    assert r.exit_code == 2
    assert "captcha" in r.output.lower() and "--from-csv" in r.output


def test_legacy_scraper_refuses_to_run(tmp_path):
    from farm.ingest import agmarknet as A
    paths = copy_project(tmp_path)
    with pytest.raises(RuntimeError, match="legacy"):
        A.run_ingest(paths, date(2024, 1, 1), date(2024, 2, 1))
