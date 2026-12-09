from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from farm.analysis import harvest_dist as H
from farm.analysis import seasonality as S
from farm.analysis import simulate as SIM
from farm.analysis.common import local_markets
from farm.analysis.report import build_report
from farm.config import Crop, Market, load_crops, load_markets, load_plots
from farm.db import build_db, load_prices
from farm.ingest.synth import generate


def toy_prices(years=(2020, 2021, 2022), base=1000.0) -> pd.DataFrame:
    """Daily prices: 2x base in June, base otherwise; year 2022 doubled."""
    rows = []
    for y in years:
        for d in pd.date_range(f"{y}-01-01", f"{y}-12-31"):
            p = base * (2 if d.month == 6 else 1) * (2 if y == 2022 else 1)
            rows.append(dict(date=d, state="TN", district="K", market="Karur", commodity="onion",
                             variety="Small", grade="FAQ", min_price=p, max_price=p, modal_price=p,
                             arrivals_tonnes=None, source="test"))
    return pd.DataFrame(rows)


MARKETS = [Market("TN", "Karur", "Karur", ["Karur"])]
CROP = Crop(key="small_onion", display_name="x", commodity="onion", duration_days=70,
            planting_months=[4], yield_t_per_acre={"flood": 8.0}, soil_ok=["red"],
            cost_per_acre={"all": 80000.0}, variety_filter=["small"], farmgate_discount=0.8)


def test_seasonal_index_toy():
    idx = S.seasonal_index(toy_prices())
    assert idx[idx["month"] == 6]["index"].iloc[0] == pytest.approx(2.0)
    assert idx[idx["month"] == 1]["index"].iloc[0] == pytest.approx(1.0)
    vol = S.yoy_volatility(toy_prices())
    assert vol["n_years"].iloc[0] == 3
    assert vol["max_yoy_change"].iloc[0] == pytest.approx(1.0)


def test_harvest_window():
    assert H.harvest_window(date(2021, 4, 1), CROP, 10) == (date(2021, 5, 31), date(2021, 6, 20))
    picking = Crop(**{**CROP.__dict__, "duration_days": 150, "harvest_span_days": 90})
    assert H.harvest_window(date(2021, 1, 1), picking, 0) == (date(2021, 3, 2), date(2021, 5, 31))


def test_breakeven():
    assert CROP.breakeven_modal("flood") == pytest.approx(80000 / (80 * 0.8))


def test_distribution_and_breakeven_fraction():
    d = H.distribution(toy_prices(), CROP, MARKETS, month=4, day=1)
    assert d.n_years == 3
    assert d.yearly == {2020: 2000.0, 2021: 2000.0, 2022: 4000.0}
    assert d.median == 2000.0 and d.frac_below_breakeven == 0.0
    cheap = H.distribution(toy_prices(base=500), CROP, MARKETS, month=4, day=1)
    assert cheap.frac_below_breakeven == pytest.approx(2 / 3)
    # variety filter excludes everything -> no years
    other = Crop(**{**CROP.__dict__, "variety_filter": ["bellary"]})
    assert H.distribution(toy_prices(), other, MARKETS, 4).n_years == 0


def test_labour_profile_prorates_picking():
    start = date(2027, 1, 1)
    o = SIM.Option("brinjal", date(2027, 1, 1), date(2027, 3, 1), date(2027, 6, 8),
                   np.ones(3), np.ones(3), 1.0, 1.0, 3)
    idx, load = SIM.labour_profile(o, start, 365)
    w = np.zeros(365)
    w[idx] = load
    assert w[0] == pytest.approx(1.0)              # planting day window
    assert w[100] == pytest.approx(14 / 100)       # inside the 100-day picking span


@pytest.fixture(scope="module")
def synth_project(tmp_path_factory):
    import shutil
    from conftest import REPO
    from farm.config import get_paths
    root = tmp_path_factory.mktemp("proj")
    shutil.copytree(REPO / "config", root / "config")
    paths = get_paths(root)
    generate(paths, years=5, end=date(2024, 12, 31), seed=1)
    info = build_db(paths)
    assert info["by_source"].keys() == {"synthetic"}
    return paths


def test_build_db_auto_excludes_synthetic_when_real_exists(synth_project, fixtures):
    from farm.ingest.csv_import import import_file
    paths = synth_project
    real = import_file(fixtures / "ceda_sample.csv")
    (paths.parquet / "csv_import").mkdir(exist_ok=True)
    real.to_parquet(paths.parquet / "csv_import" / "x.parquet", index=False)
    try:
        info = build_db(paths, include_synthetic="auto")
        assert set(info["by_source"]) == {"ceda"} and info["skipped_sources"] == ["synthetic"]
    finally:
        (paths.parquet / "csv_import" / "x.parquet").unlink()
        build_db(paths)


def test_optimiser_respects_constraints(synth_project):
    paths = synth_project
    data = load_prices(paths)
    assert data.is_synthetic
    cfg = load_crops(paths.config / "crops.yaml")
    plots = load_plots(paths.config / "plots.yaml")
    mk = local_markets(load_markets(paths.config / "markets.yaml"))
    p = SIM.SimParams(start=date(2027, 1, 1), restarts=3, n_draws=300, labour_cap_acres=2.0,
                      max_share=0.3, min_gap_days=14, max_plots_per_batch=2)
    res = SIM.optimise(data.df, cfg, plots, mk, p)
    df = res.frame()
    assert len(df) > 20
    soil = {pl.id: pl.soil for pl in plots}
    # soil compatibility
    for r in df.itertuples():
        assert soil[r.plot] in cfg.crops[r.crop].soil_ok
        assert r.plant.month in cfg.crops[r.crop].planting_months
        assert r.harvest_to <= p.start + timedelta(days=p.horizon_days)
    # no overlap on a plot (incl. turnaround)
    for _, g in df.sort_values("plant").groupby("plot"):
        for a, b in zip(g.itertuples(), list(g.itertuples())[1:]):
            assert b.plant >= a.harvest_to + timedelta(days=cfg.turnaround_days)
    # stagger + batch size
    for _, g in df.groupby("crop"):
        counts = g["plant"].value_counts()
        assert counts.max() <= p.max_plots_per_batch
        ds = sorted(counts.index)
        assert all((b - a).days >= p.min_gap_days for a, b in zip(ds, ds[1:]))
    # share of land-time
    cap = p.max_share * sum(pl.acres for pl in plots) * p.horizon_days
    occ = df.assign(o=[(r.harvest_to - r.plant).days * r.acres for r in df.itertuples()]).groupby("crop")["o"].sum()
    assert (occ <= cap + 1e-6).all()
    # labour
    assert res.labour.max() <= p.labour_cap_acres + 1e-9
    m = res.metrics
    assert m["p10_margin"] <= m["expected_margin"] <= m["p90_margin"]
    assert m["max_drawdown_mean"] >= 0


def test_evaluate_calendar_and_report(synth_project):
    paths = synth_project
    data = load_prices(paths)
    cfg = load_crops(paths.config / "crops.yaml")
    plots = load_plots(paths.config / "plots.yaml")
    markets = load_markets(paths.config / "markets.yaml")
    mk = local_markets(markets)
    p = SIM.SimParams(start=date(2027, 1, 1), n_draws=500)
    cal = pd.DataFrame({"plot": ["P01", "P02"], "crop": ["small_onion", "tomato"],
                        "plant": ["2027-04-01", "2027-06-01"]})
    m = SIM.evaluate_calendar(data.df, cfg, plots, mk, p, cal)
    assert m["n_plantings"] == 2 and m["planted_acres"] == pytest.approx(0.6)
    # report end-to-end
    p2 = SIM.SimParams(start=date(2027, 1, 1), restarts=2, n_draws=300)
    res = SIM.optimise(data.df, cfg, plots, mk, p2)
    files = SIM.save_result(res, paths.reports, data.is_synthetic)
    SIM.plot_calendar(res, p2, paths.reports / "calendar.png", "SYNTHETIC DATA")
    out = build_report(paths, data, cfg, markets, files["csv"], files["json"])
    text = out.read_text()
    assert "SYNTHETIC" in text.splitlines()[2]
    assert "Recommended planting calendar" in text and "Small onion" in text
    assert (paths.reports / "seasonality.png").exists()
