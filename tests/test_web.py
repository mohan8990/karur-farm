"""Web API (farm/web) with FastAPI's TestClient on a throwaway project with synthetic data."""

from __future__ import annotations

import shutil
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("multipart")

from fastapi.testclient import TestClient  # noqa: E402

from farm.db import build_db  # noqa: E402
from farm.ingest.synth import generate  # noqa: E402
from farm.web.app import create_app  # noqa: E402
from conftest import REPO, copy_project  # noqa: E402


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("webproj")
    paths = copy_project(root)
    shutil.copy(REPO / "README.md", root / "README.md")
    shutil.copytree(REPO / "docs", root / "docs")
    generate(paths, years=4, seed=1)
    build_db(paths)
    return paths


@pytest.fixture
def client(project, tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<!doctype html><div id=root></div>")
    (static / "assets" / "app.js").write_text("console.log(1)")
    app = create_app(project, static_dir=static)
    with TestClient(app) as c:
        yield c


def test_status_reports_synthetic_data_and_checklist(client):
    r = client.get("/api/status")
    assert r.status_code == 200
    s = r.json()
    assert s["data"]["data_source"] == "synthetic"
    assert s["banner"]["level"] == "synthetic"
    assert s["data"]["rows"] > 0 and s["data"]["latest_date"]
    assert isinstance(s["staleness_days"], int)
    keys = [c["key"] for c in s["checklist"]]
    assert keys[:3] == ["install", "data", "ingest"]
    assert any(c["label"] == "DuckDB database" and c["bytes"] > 0 for c in s["caches"])


def test_coverage_matrix(client):
    c = client.get("/api/coverage").json()
    assert c["rows"] and {"commodity", "district", "first", "last", "rows", "sources"} <= set(c["rows"][0])
    assert c["by_source"][0]["source"] == "synthetic"
    assert "onion" in c["crops_by_commodity"]


def test_crops_catalog_and_detail(client):
    c = client.get("/api/crops").json()
    keys = {r["crop"] for r in c["crops"]}
    assert {"small_onion", "gloriosa", "paddy"} <= keys
    row = next(r for r in c["crops"] if r["crop"] == "gloriosa")
    assert "senganthal" in row["aliases"] and row["tamil"]
    d = client.get("/api/crops/small_onion").json()
    assert d["editable"] and any(f["path"] == ["cost_per_acre", "seed"] for f in d["editable"])
    assert any(s["status"] == "PLACEHOLDER" for s in d["sources"])
    assert client.get("/api/crops/nope").status_code == 404


def test_crop_edit_keeps_comments_and_logs(client, project):
    before = (project.config / "crops.yaml").read_text()
    r = client.put("/api/crops/small_onion", json={"edits": [
        {"path": ["cost_per_acre", "seed"], "value": 36000},
        {"path": ["yield_t_per_acre", "flood"], "value": 5.6}], "note": "test"})
    assert r.status_code == 200, r.text
    after = (project.config / "crops.yaml").read_text()
    assert "seed: 36000" in after and "flood: 5.6" in after
    assert "# TNAU 12-16 t/ha" in after                       # trailing comment kept
    assert len(after.splitlines()) == len(before.splitlines())  # nothing else touched
    assert r.json()["crop"]["changes"][0]["note"] == "test"
    bad = client.put("/api/crops/small_onion", json={"edits": [{"path": ["duration_days"], "value": 1}]})
    assert bad.status_code == 422
    neg = client.put("/api/crops/small_onion", json={"edits": [{"path": ["cost_per_acre", "seed"], "value": -1}]})
    assert neg.status_code == 422
    (project.config / "crops.yaml").write_text(before)


def test_prices_on_synthetic_data(client):
    r = client.get("/api/prices", params={"crops": "small_onion,gloriosa,chewing_tobacco", "freq": "monthly"})
    assert r.status_code == 200
    p = r.json()
    kinds = {v["crop"]: v["kind"] for v in p["views"]}
    assert kinds == {"small_onion": "mandi", "gloriosa": "manual", "chewing_tobacco": "scenario"}
    assert p["commodities"] == ["onion"] and p["series"]
    assert {"date", "series", "modal_price", "min_price", "max_price"} <= set(p["series"][0])
    assert len(p["seasonal_index"]) in (0, 12) or p["seasonal_index"]
    assert p["yoy"] and p["synthetic"] is True
    gl = next(v for v in p["views"] if v["crop"] == "gloriosa")
    assert gl["table"] and "price_rs_per_kg" in gl["table"][0]
    d = client.get("/api/prices", params={"crops": "small_onion", "freq": "daily", "start": "2024-01-01"}).json()
    assert all(x["date"] >= "2024-01-01" for x in d["series"])


def test_harvest_with_overrides(client):
    base = client.get("/api/harvest", params={"crop": "small_onion", "plant": "2027-10-01",
                                              "method": "empirical"}).json()
    assert base["dist"]["n_years"] >= 2 and base["yearly"] and base["breakeven"] > 0
    cheap = client.get("/api/harvest", params={"crop": "small_onion", "plant": "2027-10-01",
                                               "method": "empirical", "cost": 1000}).json()
    assert cheap["expected_margin"] > base["expected_margin"]
    assert cheap["used"]["cost"] == 1000
    assert client.get("/api/harvest", params={"crop": "small_onion", "irrigation": "rain"}).status_code == 400


def test_plots_round_trip(client, project):
    before = (project.config / "plots.yaml").read_text()
    p = client.get("/api/plots").json()
    rows = p["plots"]
    assert len(rows) == 30 and p["water_sources"]
    rows[0]["notes"] = "near the gate"
    rows[1]["soil"] = "clay"
    r = client.put("/api/plots", json={"plots": rows})
    assert r.status_code == 200, r.text
    again = client.get("/api/plots").json()["plots"]
    assert again[0]["notes"] == "near the gate" and again[1]["soil"] == "clay"
    rows[2]["soil"] = "sand"
    assert client.put("/api/plots", json={"plots": rows}).status_code == 422
    (project.config / "plots.yaml").write_text(before)


def test_settings_validation_and_write(client, project):
    s = client.get("/api/config").json()
    assert s["forecast"]["use_weather"] is True and s["forecast"]["horizons"] == list(range(1, 10))
    bad = client.put("/api/config/forecast", json={**s["forecast"], "margin": 2})
    assert bad.status_code == 422
    ok = client.put("/api/config/forecast", json={**s["forecast"], "margin": 0.08, "use_weather": False})
    assert ok.status_code == 200 and ok.json()["forecast"]["margin"] == 0.08
    txt = (project.config / "forecast.yaml").read_text()
    assert "use_weather: false" in txt and "# Selection rule" in txt
    client.put("/api/config/forecast", json=s["forecast"])
    d = client.put("/api/config/defaults", json={"values": {"farmgate_discount": 0.8}})
    assert d.status_code == 200 and d.json()["settings"]["defaults"]["farmgate_discount"] == 0.8
    assert client.put("/api/config/defaults", json={"values": {"farmgate_discount": 7}}).status_code == 422
    client.put("/api/config/defaults", json={"values": {"farmgate_discount": 0.85}})


def _wait(client, jid, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_job_lifecycle_busy_cancel_and_sse(client):
    jm = client.app.state.jobs

    def fake(args, ctx):
        for i in range(int(args.get("n", 3))):
            ctx.log(f"step {i}")
            time.sleep(float(args.get("sleep", 0.01)))
        return {"done": int(args.get("n", 3))}

    jm.register("fake", fake, "test command")
    r = client.post("/api/jobs", json={"command": "fake", "args": {"n": 3}})
    assert r.status_code == 202
    j = _wait(client, r.json()["id"])
    assert j["status"] == "ok" and j["result"] == {"done": 3}
    assert any("step 2" in ln for ln in j["lines"])
    # SSE replays every line and ends with a done event
    with client.stream("GET", f"/api/jobs/{j['id']}/logs") as s:
        body = "".join(s.iter_text())
    assert "event: line" in body and "step 1" in body and "event: done" in body

    # one heavy job at a time: a second start is 409 with the running id; cancel stops it
    slow = client.post("/api/jobs", json={"command": "fake", "args": {"n": 500, "sleep": 0.02}}).json()
    busy = client.post("/api/jobs", json={"command": "fake", "args": {}})
    assert busy.status_code == 409 and busy.json()["running_job"] == slow["id"]
    assert client.post(f"/api/jobs/{slow['id']}/cancel").status_code == 200
    assert _wait(client, slow["id"])["status"] == "cancelled"
    assert client.get("/api/jobs").json()["running"] is None
    assert client.post("/api/jobs", json={"command": "nope"}).status_code == 400
    assert client.post("/api/jobs", json={"command": "simulate", "args": {"max_share": 3}}).status_code == 422


def test_csv_upload_imports_and_rebuilds(client, project, fixtures):
    with open(fixtures / "agmarknet_export.csv", "rb") as fh:
        r = client.post("/api/upload-csv", files={"file": ("agmarknet export.csv", fh, "text/csv")},
                        data={"state": "TN", "rebuild": "true"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["rows"] == 3 and out["commodities"] == ["tomato"] and out["unmapped"] == []
    assert out["saved_as"].startswith("data/raw/agmarknet/uploads/")
    assert (project.root / out["parquet"]).exists()
    assert out["build_job"]
    j = _wait(client, out["build_job"], 60)
    assert j["status"] == "ok", j
    assert any(u["rows"] == 3 for u in client.get("/api/uploads").json()["uploads"])
    # real (csv) data now exists, so build-db 'auto' drops the synthetic rows
    assert client.get("/api/status").json()["data"]["data_source"] == "real"
    # restore the synthetic database for the other tests
    for f in (project.parquet / "csv_import").glob("*.parquet"):
        f.unlink()
    build_db(project)
    bad = client.post("/api/upload-csv", files={"file": ("x.csv", b"", "text/csv")})
    assert bad.status_code == 422


def test_spa_and_docs(client):
    assert client.get("/").text.startswith("<!doctype html>")
    assert client.get("/forecast").text.startswith("<!doctype html>")      # SPA fallback
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/nope").status_code == 404
    docs = client.get("/api/docs").json()["docs"]
    assert {d["name"] for d in docs} >= {"README", "accuracy", "architecture"}
    assert client.get("/api/docs/accuracy").text.startswith("#")
    assert client.get("/api/docs/..%2F..%2Fetc%2Fpasswd").status_code == 404
    assert "root:" not in client.get("/..%2F..%2F..%2Fetc%2Fpasswd").text   # never outside static/


def test_recommend_ranks_per_soil_month_and_filters_downside(client):
    r = client.get("/api/recommend", params={"months": 2, "max_ploss": 1.0})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["has_db"] and d["synthetic"] is True and len(d["months"]) == 2
    first = d["months"][0]
    assert set(first["soils"]) == {"red", "clay"}
    red = first["soils"]["red"]["options"]
    assert red, "some crop should be plantable on red soil next month"
    margins = [o["exp_margin_per_acre"] for o in red]
    assert margins == sorted(margins, reverse=True) and len(red) <= 5
    o = red[0]
    assert {"crop", "name", "tamil", "window_from", "window_to", "p10_per_acre", "prob_loss", "reason",
            "method", "placeholder_costs", "exp_margin_per_plot"} <= set(o)
    assert o["window_from"] <= o["plant"] <= o["window_to"] and o["plant"][:7] == first["month"]
    assert abs(o["exp_margin_per_plot"] - o["exp_margin_per_acre"] * first["soils"]["red"]["plot_acres"]) < 1
    assert "red" in o["soil_ok"] and o["reason"]
    assert all("clay" in x["soil_ok"] for x in first["soils"]["clay"]["options"])
    # the downside filter only removes options, using the cached computation
    strict = client.get("/api/recommend", params={"months": 2, "max_ploss": 0.0}).json()
    for mo in strict["months"]:
        for s in mo["soils"].values():
            assert all(x["prob_loss"] is None or x["prob_loss"] <= 0 for x in s["options"])
    assert strict["cached"] == d["cached"]
    assert client.get("/api/recommend", params={"months": 9}).status_code == 400
    assert client.get("/api/recommend", params={"irrigation": "rain"}).status_code == 400


def test_attention_lists_synthetic_and_update_action(client):
    a = client.get("/api/attention").json()
    keys = [i["key"] for i in a["items"]]
    assert keys[0] == "synthetic"
    syn = a["items"][0]
    assert syn["level"] == "critical" and syn["action"]["command"] == "ingest"
    assert a["update"]["command"] == "refresh"
    # nothing has been fetched from CEDA in the throwaway project: Update = quick ingest + re-model
    assert a["update"]["mode"] == "quick" and a["update"]["args"] == {"profile": "quick"}
