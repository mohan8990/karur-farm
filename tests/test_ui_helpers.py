"""Smoke tests for the Streamlit UI's data helpers (farm/ui/helpers.py; no Streamlit needed)."""

from datetime import date

import pandas as pd
import pytest

from conftest import copy_project
from farm.analysis import simulate as SIM
from farm.db import build_db, load_prices
from farm.ingest.synth import generate
from farm.ui import helpers as U


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    paths = copy_project(tmp_path_factory.mktemp("ui"))
    generate(paths, years=4, seed=3)
    build_db(paths)
    return paths


def test_data_loading_catalog_and_prices(synth):
    from farm.pipeline import data_status
    ds = data_status(synth)
    level, text = U.data_banner(ds)
    assert ds["data_source"] == "synthetic" and level == "synthetic" and "SYNTHETIC" in text
    assert U.data_banner({"data_source": "real", "latest_date": "2025-10-30", "rows": 12})[1] == \
        "CEDA archive, latest date 2025-10-30, 12 rows"

    cfg, plots, mk = U.load_config(synth)
    cat = U.catalog_table(cfg)
    assert len(cat) == len(cfg.crops) and {"tier", "soil", "water", "labour", "market_channel"} <= set(cat)
    assert set(U.filter_catalog(cat, tier=["A"])["tier"]) == {"A"}
    assert all("clay" in s for s in U.filter_catalog(cat, soil=["clay"])["soil"])
    src = U.sources_table(cfg.crops["gloriosa"])
    assert {"sourced", "PLACEHOLDER"} & set(src["status"])
    assert "display_name" in U.raw_crop_entry(synth, "tomato")

    df = load_prices(synth).df
    s = U.price_series(df, ["onion"], ["Dindigul"], "monthly")
    assert not s.empty and set(s["series"]) == {"onion @ Dindigul"}
    assert (s["min_price"] <= s["modal_price"]).all() and (s["modal_price"] <= s["max_price"]).all()
    y = U.yoy_table(s)
    assert y["year"].is_monotonic_increasing and y["yoy_pct"].isna().sum() == 1

    v = U.harvest_view(df, cfg, mk, "small_onion", date(2027, 4, 1))
    assert len(v.prices) >= 3 and v.p10_margin <= v.expected_margin <= v.p90_margin
    cheaper = U.harvest_view(df, cfg, mk, "small_onion", date(2027, 4, 1),
                             cost=cfg.crops["small_onion"].total_cost_per_acre - 10_000)
    assert cheaper.expected_margin == pytest.approx(v.expected_margin + 10_000)
    assert cheaper.breakeven < v.breakeven
    sc = U.harvest_view(df, cfg, mk, "chewing_tobacco", date(2027, 4, 1))    # scenario crop
    assert sc.weights.sum() == pytest.approx(1.0) and len(U.harvest_frame(sc)) == len(sc.labels)


def test_calendar_table_builders_and_scoring(synth):
    cfg, plots, mk = U.load_config(synth)
    df = load_prices(synth).df
    p = SIM.SimParams(start=date(2027, 1, 1), restarts=1, n_draws=300)
    res = SIM.optimise(df, cfg, plots, mk, p)
    plan = res.frame()
    t = U.plan_table(plan)
    assert list(t.columns) == ["plot", "soil", "crop", "planting_date", "harvest_window",
                               "exp_margin_rs", "p10_margin_rs"]
    assert len(t) == len(plan) and t["harvest_window"].str.contains(" - ").all()
    g = U.gantt_frame(plan)
    assert set(g["phase"]) <= {"growing", "harvest"} and (g["end"] > g["start"]).all()
    lab = U.labour_series(plan, p.start, p.horizon_days)
    assert len(lab) == p.horizon_days + 1
    assert lab["acres"].to_numpy() == pytest.approx(res.labour)          # same measure as the optimiser
    assert U.crop_mix(plan)["acres"].sum() == pytest.approx(plan["acres"].sum())

    cal = pd.read_csv(pd.io.common.BytesIO(U.calendar_csv_bytes(plan)))
    assert U.validate_calendar(cal, cfg, plots) == []
    m, scored = U.score_calendar(df, cfg, plots, mk, cal, p)
    assert len(scored) == len(plan) and m["n_plantings"] == len(plan)
    bad = pd.DataFrame({"plot": ["P99"], "crop": ["unobtainium"], "plant": ["soon"]})
    errs = U.validate_calendar(bad, cfg, plots)
    assert len(errs) == 3


def test_plots_yaml_round_trip(tmp_path):
    from farm.config import load_plots
    paths = copy_project(tmp_path)
    path = paths.config / "plots.yaml"
    before = path.read_text()
    df, ws = U.plots_table(path)
    assert len(df) == 30 and ws == ["open_well_1", "open_well_2", "borewell_1"]
    df.loc[0, "notes"] = "near the gate: waterlogs in Nov"
    df.loc[1, "soil"] = "clay"
    df = pd.concat([df, pd.DataFrame([{"id": "P31", "acres": 0.25, "soil": "red", "water_source": "",
                                       "notes": ""}])], ignore_index=True)
    U.save_plots(path, df)
    text = path.read_text()
    assert text.split("\n", 1)[0] == before.split("\n", 1)[0]            # header comment kept
    assert "open_well_1: {type: open_well, pump_hp: 12.5}" in text
    plots = load_plots(path)
    assert len(plots) == 31 and plots[1].soil == "clay" and plots[30].acres == 0.25
    assert U.plots_table(path)[0].loc[0, "notes"] == "near the gate: waterlogs in Nov"
    dup = df.copy()
    dup.loc[2, "id"] = "P01"
    with pytest.raises(ValueError, match="duplicate"):
        U.save_plots(path, dup)


def test_every_crop_is_on_the_prices_page_and_searchable(synth):
    paths, data = synth, load_prices(synth)
    cfg, _, _ = U.load_config(paths)
    opts = U.crop_options(cfg)
    assert set(opts) == set(cfg.crops)                         # EVERY crop, data or not
    for k, lab in opts.items():
        c = cfg.crops[k]
        assert c.display_name in lab and f"({k})" in lab and (c.tamil_name in lab)
        for a in c.aliases:
            assert a in lab

    def find(text):
        return {k for k, lab in opts.items() if text.lower() in lab.lower()}   # Streamlit's type-ahead
    assert "paddy" in find("padd") and "paddy" in find("nel")
    assert "gloriosa" in find("senganthal") and "gloriosa" in find("senkanthal")
    assert "gloriosa" in find("glory lily") and "gloriosa" in find("செங்காந்தள்")
    assert "small_onion" in find("chinna vengayam") and "small_onion" in find("shallot")
    assert {"moringa_annual", "moringa_ratoon"} <= find("murungai")
    cat = U.catalog_table(cfg)
    assert set(U.search_crops(cat, "senganthal")["crop"]) == {"gloriosa"}
    assert "paddy" in set(U.search_crops(cat, "padd")["crop"])
    assert "small_onion" in set(U.search_crops(cat, "chinnavengayam")["crop"])
    assert len(U.search_crops(cat, "")) == len(cat)
    # every crop renders something on the Prices page
    kinds = {k: U.crop_price_view(cfg, data.df, paths, k).kind for k in cfg.crops}
    assert kinds["gloriosa"] == "manual" and kinds["chewing_tobacco"] == "scenario"
    assert kinds["paddy"] == "mandi"
    assert set(kinds.values()) <= {"mandi", "manual", "scenario"}
    v = U.crop_price_view(cfg, data.df, paths, "gloriosa")
    assert "no daily mandi series" in v.note and {"price_rs_per_kg", "price_rs_per_quintal"} <= set(v.table)
    assert (v.table["price_rs_per_quintal"] == v.table["price_rs_per_kg"] * 100).all()
    no_paddy = data.df[data.df["commodity"] != "paddy"]
    v = U.crop_price_view(cfg, no_paddy, paths, "paddy")
    assert v.kind == "mandi_no_rows" and "run a refresh" in v.note and "floor" in v.note


def test_synthetic_generator_covers_every_mandi_priced_crop(synth):
    paths, data = synth, load_prices(synth)
    cfg, _, _ = U.load_config(paths)
    have = set(data.df["commodity"])
    need = {c.commodity for c in cfg.crops.values() if c.price_source == "agmarknet"}
    assert need <= have, sorted(need - have)


def test_forecast_page_helpers():
    fc = pd.DataFrame([{"crop": "tomato", "commodity": "tomato", "scope": s, "kind": "from_origin",
                        "origin": pd.Timestamp("2025-10-01"), "horizon": h,
                        "target_month": pd.Timestamp("2025-10-01") + pd.DateOffset(months=h),
                        "model": "ridge", "q10": 1.0, "q50": 2.0, "q90": 3.0, "label": "",
                        "price_at_origin": 2.0} for s in ("state:TN", "local", "district:Karur")
                       for h in range(1, 10)])
    assert U.forecast_scopes(fc, "tomato")[:2] == ["local", "state:TN"]
    assert list(U.forecast_fan(fc, "tomato", "local")["horizon"]) == list(range(1, 10))
    met = pd.DataFrame([{"commodity": "tomato", "scope": "local", "horizon": h, "model": m, "n": 10,
                         "n_origins": 30, "mape": 0.1 if m == "ridge" else 0.2,
                         "pinball": 0.5 if m == "ridge" else 1.0, "coverage": 0.8}
                        for h in (1, 2) for m in ("seasonal_naive", "ridge", "climatology")])
    sel = {"choices": {"tomato": {"1": {"model": "ridge"}, "2": {"model": "seasonal_naive"}}}}
    bt = U.backtest_table(met, sel, "tomato")
    r = bt[(bt.model == "ridge") & (bt.horizon == 1)].iloc[0]
    assert r["chosen"] and r["skill"] == pytest.approx(0.5) and r["mape_pct"] == pytest.approx(10.0)
    assert bt[(bt.model == "seasonal_naive")]["skill"].eq(0).all()
    pv = U.backtest_pivot(bt, "skill")
    assert pv.set_index("model").at["ridge", "h1"].startswith("*")
