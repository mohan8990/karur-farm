"""Comment-preserving YAML edits (farm/web/yaml_edit.py) and the refresh stop flag.
No web dependencies needed."""

from __future__ import annotations

import threading

import pytest

from conftest import copy_project
from farm.config import load_crops, load_forecast_settings
from farm.pipeline import RefreshOptions, run_refresh
from farm.web.yaml_edit import EditError, apply_edits, read_log


def test_nested_multi_year_cost_edit_keeps_everything_else(tmp_path):
    paths = copy_project(tmp_path)
    f = paths.config / "crops.yaml"
    before = f.read_text().splitlines()
    log = paths.config / "log.jsonl"
    ch = apply_edits(f, ["crops", "gloriosa"], [{"path": ["cost_per_acre", "recurring", "operational"],
                                                  "value": 210000}],
                     lambda p: load_crops(p, paths.manual), log_path=log, note="2027 quote")
    assert ch == [{"field": "gloriosa.cost_per_acre.recurring.operational", "old": "200000", "new": "210000"}]
    after = f.read_text().splitlines()
    diff = [(a, b) for a, b in zip(before, after) if a != b]
    assert len(after) == len(before) and len(diff) == 1
    assert "operational: 210000" in diff[0][1] and "# study yrs 2-3" in diff[0][1]
    assert load_crops(f, paths.manual).crops["gloriosa"].cost_per_acre
    assert read_log(log)[0]["note"] == "2027 quote"


def test_scalar_default_edit_and_rejections(tmp_path):
    paths = copy_project(tmp_path)
    f = paths.config / "crops.yaml"
    apply_edits(f, ["defaults"], [{"path": ["farmgate_discount"], "value": 0.8}],
                lambda p: load_crops(p, paths.manual))
    assert load_crops(f, paths.manual).farmgate_discount == 0.8
    assert "farmgate_discount: 0.8      # PLACEHOLDER" in f.read_text()
    text = f.read_text()
    with pytest.raises(EditError):
        apply_edits(f, ["crops", "tomato"], [{"path": ["cost_per_acre", "nope"], "value": 1}], lambda p: None)
    with pytest.raises(EditError):
        apply_edits(f, ["crops", "nope"], [{"path": ["duration_days"], "value": 1}], lambda p: None)
    with pytest.raises(EditError):      # the loader rejects the result -> file untouched
        apply_edits(f, ["crops", "tomato"], [{"path": ["yield_t_per_acre", "flood"], "value": 3}],
                    lambda p: (_ for _ in ()).throw(ValueError("rejected")))
    assert f.read_text() == text


def test_forecast_settings_defaults_and_overrides(tmp_path):
    paths = copy_project(tmp_path)
    fs = load_forecast_settings(paths)
    assert (fs.use_weather, fs.margin, fs.min_origins, fs.horizons) == (True, 0.05, 24, tuple(range(1, 10)))
    (paths.config / "forecast.yaml").write_text("forecast:\n  use_weather: false\n  horizons: [3, 1]\n")
    fs = load_forecast_settings(paths)
    assert (fs.use_weather, fs.margin, fs.horizons) == (False, 0.05, (1, 3))


def test_refresh_stop_flag_stops_before_the_next_step(tmp_path):
    paths = copy_project(tmp_path)
    stop = threading.Event()
    stop.set()
    st = run_refresh(paths, RefreshOptions(skip_ingest=True), log=lambda m: None, stop=stop)
    assert st["ok"] is False
    assert any("cancelled by user" in w for w in st["warnings"])
    assert [s["step"] for s in st["steps"]] == ["ingest"]       # nothing after the skipped ingest ran
