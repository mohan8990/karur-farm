"""Crop catalog schema, manual_annual / scenario price sources and multi-year crops."""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from typer.testing import CliRunner

from conftest import REPO, copy_project
from farm.analysis import harvest_dist as H
from farm.analysis import simulate as SIM
from farm.config import (
    CATEGORIES, LEVELS, MARKET_CHANNELS, PRICE_SOURCES, SOILS, TIERS, CropConfigError, load_crops,
    load_manual_prices,
)

CROPS_YAML = REPO / "config" / "crops.yaml"


@pytest.fixture(scope="module")
def cfg():
    return load_crops(CROPS_YAML)


# --------------------------------------------------------------------------
# schema
# --------------------------------------------------------------------------


def test_every_crop_validates_against_schema(cfg):
    raw = yaml.safe_load(CROPS_YAML.read_text())["crops"]
    assert set(raw) == set(cfg.crops)
    assert len(cfg.crops) >= 50
    for key, c in cfg.crops.items():
        r = raw[key]
        for fld in ("display_name", "tamil_name", "category", "tier", "tier_reason", "price_source",
                    "duration_days", "planting_months", "water_need", "labour_intensity",
                    "soil_ok", "market_channel"):
            assert fld in r, f"{key}: missing {fld}"
        assert c.tamil_name and c.display_name
        assert c.category in CATEGORIES and c.tier in TIERS and c.price_source in PRICE_SOURCES
        assert c.water_need in LEVELS and c.labour_intensity in LEVELS
        assert set(c.soil_ok) <= set(SOILS) and set(c.market_channel) <= set(MARKET_CHANNELS)
        assert c.duration_days > 0 and all(1 <= m <= 12 for m in c.planting_months)
        assert c.yield_units("flood") > 0 and c.yield_units("drip") >= c.yield_units("flood")
        assert all(v >= 0 for v in c.cost_per_acre.values()) and c.total_cost_per_acre > 0
        if c.tier == "C":
            assert c.tier_reason
        if c.multi_year:
            assert 0 <= c.years_to_first_harvest < c.crop_life_years
            assert c.establishment_cost > 0 and c.harvest_offsets_years()
        if c.price_source == "agmarknet":
            assert c.commodity
        if c.price_source == "scenario":
            assert abs(sum(s.probability for s in c.scenarios) - 1) < 1e-9
        for fld, url in c.sources.items():
            assert str(url).startswith("http"), (key, fld)
        assert np.isfinite(c.breakeven_modal("flood")) and c.breakeven_modal("flood") > 0


def test_every_agmarknet_crop_has_an_id(cfg):
    ids = yaml.safe_load((REPO / "config" / "agmarknet_ids.yaml").read_text())["commodities"]
    for key, c in cfg.crops.items():
        if c.price_source == "agmarknet":
            assert c.commodity in ids, f"{key}: commodity {c.commodity!r} not in agmarknet_ids.yaml"
            assert ids[c.commodity]["verified"] is False
        for s in c.supplementary_series:
            assert s in ids


def test_catalog_contents(cfg):
    c = cfg.crops
    for must in ("small_onion", "gloriosa", "chewing_tobacco", "betel_vine", "moringa_annual",
                 "coconut", "paddy", "fodder_napier", "jasmine", "sugarcane"):
        assert must in c
    assert c["gloriosa"].price_source == "manual_annual" and c["gloriosa"].multi_year
    assert c["gloriosa"].tier == "A" and "TOXIC" in c["gloriosa"].notes
    assert "REGULATORY" in c["chewing_tobacco"].notes
    assert c["paddy"].soil_ok == ["clay"] and c["paddy"].tier == "C"
    assert c["coconut"].unit_kind == "count"
    # hill crops were dropped
    for dropped in ("potato", "cabbage", "cardamom", "coffee", "carrot"):
        assert dropped not in c
    # multi-year crops are excluded by default
    assert not any(x.multi_year for x in cfg.enabled().values())
    assert any(x.multi_year for x in cfg.enabled(include_multi_year=True).values())


def _write_cfg(tmp_path: Path, crop: dict, manual: dict[str, str] | None = None) -> Path:
    (tmp_path / "config").mkdir(exist_ok=True)
    p = tmp_path / "config" / "crops.yaml"
    p.write_text(yaml.safe_dump({"defaults": {}, "crops": {"x": crop}}))
    if manual:
        (tmp_path / "data" / "manual").mkdir(parents=True, exist_ok=True)
        for k, v in manual.items():
            (tmp_path / "data" / "manual" / f"{k}.csv").write_text(v)
    return p


BASE = dict(display_name="X", tamil_name="எக்ஸ்", category="vegetable", tier="B", tier_reason="r",
            commodity="onion", price_source="agmarknet", duration_days=90, planting_months=[1],
            yield_t_per_acre={"flood": 1.0}, cost_per_acre={"all": 100}, soil_ok=["red"],
            market_channel=["apmc_mandi"])


@pytest.mark.parametrize("patch,msg", [
    ({"tier": "C", "tier_reason": ""}, "tier_reason"),
    ({"category": "weed"}, "category"),
    ({"soil_ok": ["sand"]}, "soil_ok"),
    ({"market_channel": ["ebay"]}, "market_channel"),
    ({"planting_months": [13]}, "planting_months"),
    ({"price_source": "scenario", "scenarios": [{"name": "a", "probability": 0.5, "price": 1}]}, "sum to 1"),
    ({"multi_year": True, "years_to_first_harvest": 1, "crop_life_years": 3}, "establishment"),
    ({"price_source": "manual_annual"}, "missing"),
    ({"commodity": None}, "commodity"),
    ({"yield_kg_per_acre": {"flood": 5}}, "exactly one"),
])
def test_schema_rejects_bad_entries(tmp_path, patch, msg):
    crop = {**BASE, **patch}
    with pytest.raises(CropConfigError, match=msg):
        load_crops(_write_cfg(tmp_path, crop))


# --------------------------------------------------------------------------
# manual_annual
# --------------------------------------------------------------------------


def test_manual_csv_loads_and_documents_units():
    df = load_manual_prices(REPO / "data" / "manual" / "gloriosa.csv")
    assert list(df.columns[:4]) == ["year", "price_rs_per_kg", "source_url", "note"]
    assert df["source_url"].str.startswith("http").all()
    got = df.groupby("year")["price_rs_per_kg"].mean()
    assert got[2011] == 1750 and got[2025] == 3000 and got[2026] == 6000  # 5000 & 7000 averaged
    assert len(got) >= 8


def test_manual_annual_bootstrap(tmp_path):
    csv = "year,price_rs_per_kg,source_url,note\n2020,10,http://a,\n2021,30,http://b,\n"
    crop = {**BASE, "price_source": "manual_annual", "commodity": None}
    cfg = load_crops(_write_cfg(tmp_path, crop, {"x": csv}))
    c = cfg.crops["x"]
    assert c.manual_prices == {2020: 1000.0, 2021: 3000.0}          # Rs/kg -> Rs/quintal
    book = SIM.PriceBook(pd.DataFrame(columns=["commodity"]), cfg, [], crops=cfg.crops)
    c.manual_jitter_sigma = 0.0
    ctx = SIM.DrawContext(book, 4000, np.random.default_rng(0))
    p, ym = ctx.prices(c, date(2027, 1, 1), 0, 0.25)
    assert set(np.unique(p)) == {1000.0, 3000.0} and (ym == 1).all()
    assert abs((p == 1000).mean() - 0.5) < 0.05
    # two plantings harvesting in the same calendar year share the draw
    p2, _ = ctx.prices(c, date(2027, 2, 1), 0, 0.25)
    assert (p == p2).all()
    # jitter is mean-preserving
    c.manual_jitter_sigma = 0.3
    ctx = SIM.DrawContext(book, 20000, np.random.default_rng(1))
    p, _ = ctx.prices(c, date(2027, 1, 1), 0, 0.25)
    assert len(np.unique(p)) > 100 and abs(p.mean() / 2000 - 1) < 0.03
    d = H.distribution_any(pd.DataFrame(columns=["commodity"]), c, [], 1)
    assert d.n_years == 2 and d.price_source == "manual_annual" and d.median == 2000


def test_manual_recent_years(cfg):
    assert sorted(cfg.crops["sugarcane"].manual_prices) == [2023, 2024, 2025, 2026]


# --------------------------------------------------------------------------
# scenario
# --------------------------------------------------------------------------


def scenario_cfg(tmp_path, **extra):
    crop = {**BASE, "price_source": "scenario", "commodity": None, "scenario_price_unit": "kg",
            "scenarios": [{"name": "low", "probability": 0.25, "price": 10, "yield_multiplier": 0.5},
                          {"name": "high", "probability": 0.75, "price": 30}], **extra}
    return load_crops(_write_cfg(tmp_path, crop))


def test_scenario_sampling_and_units(tmp_path):
    cfg = scenario_cfg(tmp_path)
    c = cfg.crops["x"]
    assert [s.price for s in c.scenarios] == [1000.0, 3000.0]       # Rs/kg -> Rs/quintal
    book = SIM.PriceBook(pd.DataFrame(columns=["commodity"]), cfg, [], crops=cfg.crops)
    ctx = SIM.DrawContext(book, 20000, np.random.default_rng(0))
    p, ym = ctx.prices(c, date(2027, 1, 1), 0, 0.25)
    assert abs((p == 1000).mean() - 0.25) < 0.02
    assert (ym[p == 1000] == 0.5).all() and (ym[p == 3000] == 1.0).all()
    # margin per acre: 1 t = 10 qtl x 0.85 x price x yield_mult - 100
    m = SIM.margin_samples(c, date(2027, 1, 1), ctx, "flood")
    assert set(np.round(np.unique(m))) == {10 * 0.85 * 1000 * 0.5 - 100, 10 * 0.85 * 3000 - 100}
    d = H.distribution_any(pd.DataFrame(columns=["commodity"]), c, [], 1)
    assert d.n_years == 0 and d.p10 == 1000 and d.median == 3000


# --------------------------------------------------------------------------
# multi-year
# --------------------------------------------------------------------------


def test_multi_year_cashflows(tmp_path):
    crop = {**BASE, "price_source": "scenario", "commodity": None, "scenario_price_unit": "kg",
            "scenarios": [{"name": "only", "probability": 1.0, "price": 10}],
            "multi_year": True, "years_to_first_harvest": 0.5, "crop_life_years": 3.0,
            "yield_ramp": [0.5, 1.0], "harvest_span_days": 60,
            "yield_kg_per_acre": {"flood": 1000}, "farmgate_discount": 1.0,
            "cost_per_acre": {"establishment": {"plants": 5000}, "recurring": {"upkeep": 1000}}}
    crop.pop("yield_t_per_acre")
    cfg = load_crops(_write_cfg(tmp_path, crop))
    c = cfg.crops["x"]
    assert c.harvest_offsets_years() == [0.5, 1.5, 2.5]
    assert c.recurring_schedule() == [(0.0, 1.0), (1.0, 1.0), (2.0, 1.0)]
    book = SIM.PriceBook(pd.DataFrame(columns=["commodity"]), cfg, [], crops=cfg.crops)
    ctx = SIM.DrawContext(book, 10, np.random.default_rng(0))
    ev = SIM.planting_cashflows(c, date(2027, 7, 1), ctx, "flood")
    costs = [(t, a[0]) for t, a in ev if a[0] < 0]
    revs = [(t, a[0]) for t, a in ev if a[0] > 0]
    assert costs == [(0, -5000), (0, -1000), (365, -1000), (730, -1000)]
    # 1000 kg x Rs 10/kg x ramp (0.5, 1, 1); revenue at mid-season
    assert revs == [(212, 5000.0), (578, 10000.0), (942, 10000.0)]
    assert SIM.margin_samples(c, date(2027, 7, 1), ctx, "flood")[0] == 25000 - 8000
    assert c.breakeven_modal("flood") == pytest.approx(8000 / 25)            # Rs/qtl
    assert H.exp_margin_per_acre(c, 1000.0, "flood") == pytest.approx((25000 - 8000) / 3)


@pytest.fixture(scope="module")
def synth_paths(tmp_path_factory):
    from farm.db import build_db
    from farm.ingest.synth import generate
    paths = copy_project(tmp_path_factory.mktemp("cat"))
    generate(paths, years=5, end=date(2024, 12, 31), seed=3)
    build_db(paths)
    return paths


def test_optimiser_multi_year_flag_and_cap(synth_paths):
    from farm.analysis.common import local_markets
    from farm.config import load_markets, load_plots
    from farm.db import load_prices
    paths = synth_paths
    data = load_prices(paths)
    cfg = load_crops(paths.config / "crops.yaml")
    plots = load_plots(paths.config / "plots.yaml")
    mk = local_markets(load_markets(paths.config / "markets.yaml"))
    base = dict(start=date(2027, 1, 1), restarts=2, n_draws=300)
    res = SIM.optimise(data.df, cfg, plots, mk, SIM.SimParams(**base))
    assert not any(cfg.crops[a.crop].multi_year for a in res.assignments)
    assert res.metrics["multi_year_plantings"] == 0
    # with multi-year crops and a cap of 10% of 9 acres -> at most 3 plots of 0.3 acre
    p = SIM.SimParams(**base, include_multi_year=True, max_multi_year_share=0.10)
    res = SIM.optimise(data.df, cfg, plots, mk, p)
    my = [a for a in res.assignments if cfg.crops[a.crop].multi_year]
    total = sum(pl.acres for pl in plots)
    assert sum(a.acres for a in my) <= 0.10 * total + 1e-9
    assert res.metrics["multi_year_acres"] == pytest.approx(sum(a.acres for a in my))
    for a in my:   # a multi-year planting holds its plot for the rest of the horizon
        later = [b for b in res.assignments if b.plot == a.plot and b.plant > a.plant]
        assert not later
    m = res.metrics
    assert m["p10_margin"] <= m["expected_margin"] <= m["p90_margin"]


def test_evaluate_calendar_with_manual_and_multi_year(synth_paths):
    from farm.analysis.common import local_markets
    from farm.config import load_markets, load_plots
    from farm.db import load_prices
    paths = synth_paths
    cfg = load_crops(paths.config / "crops.yaml")
    cal = pd.DataFrame({"plot": ["P01", "P02", "P03", "P04"],
                        "crop": ["gloriosa", "chewing_tobacco", "jasmine", "small_onion"],
                        "plant": ["2027-07-15", "2027-10-01", "2027-07-01", "2027-04-01"]})
    m = SIM.evaluate_calendar(load_prices(paths).df, cfg, load_plots(paths.config / "plots.yaml"),
                              local_markets(load_markets(paths.config / "markets.yaml")),
                              SIM.SimParams(start=date(2027, 1, 1), n_draws=500), cal)
    assert m["n_plantings"] == 4 and m["multi_year_plantings"] == 2
    # gloriosa establishment (~4.5 lakh/acre x 0.3) must show up as working capital at risk
    assert m["peak_working_capital_mean"] > 0.3 * 450000 * 0.9
    assert m["p10_margin"] < m["p90_margin"]


def test_table_all_covers_all_price_sources(synth_paths):
    from farm.analysis.common import local_markets
    from farm.config import load_markets
    from farm.db import load_prices
    paths = synth_paths
    cfg = load_crops(paths.config / "crops.yaml")
    t = H.table_all(load_prices(paths).df, cfg, local_markets(load_markets(paths.config / "markets.yaml")),
                    include_multi_year=True)
    assert set(t["price_source"]) == {"agmarknet", "manual_annual", "scenario"}
    assert set(t["crop"]) == set(cfg.enabled(include_multi_year=True))
    g = t[t["crop"] == "gloriosa"].iloc[0]
    assert g["n_years"] >= 8 and g["breakeven"] > 100000            # Rs/quintal of seed


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def test_farm_crops_cli(monkeypatch, tmp_path):
    from farm.cli import app
    copy_project(tmp_path)
    monkeypatch.setenv("KARUR_FARM_ROOT", str(tmp_path))
    r = CliRunner().invoke(app, ["crops", "--tier", "A", "--markdown"])
    assert r.exit_code == 0, r.output
    assert "gloriosa" in r.output and "small_onion" in r.output and "| B |" not in r.output
    r = CliRunner().invoke(app, ["crops", "--category", "flower", "--markdown"])
    assert "jasmine" in r.output and "tomato" not in r.output
