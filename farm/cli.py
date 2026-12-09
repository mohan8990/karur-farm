"""`farm` command-line interface."""

from __future__ import annotations

import json
import logging
import shutil
from datetime import date, datetime
from pathlib import Path
from typing import List, Optional

import pandas as pd
import typer
import yaml
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from farm.config import get_paths, load_crops, load_ids, load_markets, load_plots
from farm.db import SYNTH_BANNER, build_db, load_prices

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="Crop selection & mandi price analysis for the Karur farm.")
console = Console(width=max(140, shutil.get_terminal_size((140, 40)).columns))


def _banner_if_synthetic(sources: list[str]) -> None:
    if "synthetic" in sources:
        console.print(Panel(f"[bold]{SYNTH_BANNER}[/bold]", style="bold red", title="SYNTHETIC DATA"))


def _parse_day(s: Optional[str]) -> Optional[date]:
    return datetime.strptime(s, "%Y-%m-%d").date() if s else None


def _show(df: pd.DataFrame, title: str, max_rows: int = 40) -> None:
    t = Table(title=title, show_lines=False)
    for c in df.columns:
        t.add_column(str(c))
    for row in df.head(max_rows).itertuples(index=False):
        t.add_row(*[(f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.2f}") if isinstance(v, float) else str(v)
                    for v in row])
    console.print(t)
    if len(df) > max_rows:
        console.print(f"... {len(df) - max_rows} more rows")


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(level=logging.INFO if verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")


AGMARKNET_CAPTCHA_MSG = """\
agmarknet.gov.in is now "Agmarknet 2.0": a React app whose every report form needs an
image CAPTCHA. The old SearchCmmMkt.aspx endpoint the legacy scraper used is gone, and this
tool will not try to get around the captcha.

What to do instead:
  1. Bulk history comes from the CEDA (Ashoka University) mirror - no captcha:
         farm ingest                      # same as: farm ingest --source ceda
     CEDA lags about 13 months (latest date seen: 2025-10-30).
  2. Fill the last ~13 months by hand from Agmarknet 2.0: open the price report, solve the
     captcha, export CSV/Excel for your commodity + Tamil Nadu + the date range, then
         farm ingest --from-csv ~/Downloads/<export>.csv --state TN
     Per-market rows from these exports take precedence over CEDA district averages
     for the same date in `farm build-db`.
"""


@app.command()
def ingest(
    source: str = typer.Option("ceda", "--source", "-s",
                               help="ceda (default, primary) | agmarknet (prints the captcha/CSV instructions)"),
    start: str = typer.Option("2015-01-01", help="first date (YYYY-MM-DD)"),
    end: Optional[str] = typer.Option(None, help="last date (default: today)"),
    commodity: Optional[List[str]] = typer.Option(None, "--commodity", "-c",
                                                  help="commodity key(s) from ceda_ids.yaml; default all"),
    sleep: float = typer.Option(0.75, help="seconds between live requests"),
    arrivals: bool = typer.Option(True, "--arrivals/--no-arrivals", help="also fetch /api/quantities"),
    monthly: bool = typer.Option(True, "--monthly/--no-monthly",
                                 help="also fetch state-level monthly history back to 2006"),
    parse_only: bool = typer.Option(False, help="re-parse cached JSON only; no network"),
    dry_run: bool = typer.Option(False, help="print the request plan and sample request bodies"),
    from_csv: Optional[List[Path]] = typer.Option(None, "--from-csv",
                                                  help="import an Agmarknet 2.0 export / CEDA CSV you downloaded"),
    fmt: str = typer.Option("auto", "--format", help="auto | agmarknet | ceda (for --from-csv)"),
    state: str = typer.Option("", help="state code to stamp on --from-csv rows lacking a State column"),
    arrivals_unit: str = typer.Option("tonnes", help="tonnes | quintals (for --from-csv)"),
    legacy_scraper: bool = typer.Option(False, "--legacy-scraper", hidden=True,
                                        help="run the old (non-functional) agmarknet.gov.in HTML scraper"),
) -> None:
    """Fetch mandi prices: CEDA mirror (default) or import downloaded CSVs (--from-csv)."""
    paths = get_paths()
    if from_csv:
        from farm.ingest.csv_import import import_file
        ids = load_ids(paths.config / "agmarknet_ids.yaml")
        out_dir = paths.parquet / "csv_import"
        out_dir.mkdir(parents=True, exist_ok=True)
        for f in from_csv:
            df = import_file(f, state=state, fmt=fmt, ids=ids, arrivals_unit=arrivals_unit)
            dest = out_dir / f"{Path(f).stem}.parquet"
            df.to_parquet(dest, index=False)
            console.print(f"{f} -> {dest}: {len(df):,} rows; commodities "
                          f"{sorted(df['commodity'].unique())[:8]}; markets {df['market'].nunique()}")
        return
    if source == "agmarknet":
        if not legacy_scraper:
            console.print(Panel(AGMARKNET_CAPTCHA_MSG, title="Agmarknet 2.0 is captcha-gated",
                                style="yellow"), markup=False)
            raise typer.Exit(code=2)
        from farm.ingest.agmarknet import run_ingest as legacy_ingest
        summary = legacy_ingest(
            paths, _parse_day(start), _parse_day(end) or date.today(), commodities=commodity,
            sleep_s=max(sleep, 1.5), parse_only=parse_only, dry_run=dry_run,
            progress=lambda m: console.print(m), force_legacy=True)
        console.print_json(json.dumps(summary, default=str))
        return
    if source != "ceda":
        raise typer.BadParameter("--source must be ceda or agmarknet")
    from farm.ingest.ceda import run_ingest as ceda_ingest
    summary = ceda_ingest(
        paths, _parse_day(start), _parse_day(end) or date.today(), commodities=commodity,
        arrivals=arrivals, monthly=monthly, sleep_s=sleep, parse_only=parse_only, dry_run=dry_run,
        progress=lambda m: console.print(m, markup=False))
    if not dry_run:
        console.print_json(json.dumps(summary, default=str))


@app.command("dev-synth")
def dev_synth(years: int = 10, seed: int = 42) -> None:
    """Generate SYNTHETIC price data (no network) into data/parquet/synthetic/."""
    from farm.ingest.synth import generate
    paths = get_paths()
    counts = generate(paths, years=years, seed=seed)
    console.print(Panel(f"Wrote SYNTHETIC data for {len(counts)} commodities "
                        f"({sum(counts.values()):,} rows) to {paths.parquet / 'synthetic'}.\n"
                        "These are NOT real prices.", style="bold red", title="SYNTHETIC DATA"))


@app.command("build-db")
def build_db_cmd(include_synthetic: str = typer.Option(
        "auto", help="auto (only if no real data) | yes | no")) -> None:
    """Build data/karur.duckdb from data/parquet/**."""
    info = build_db(get_paths(), include_synthetic=include_synthetic)
    console.print(info)
    _banner_if_synthetic(list(info["by_source"]))


@app.command()
def seasonality(commodity: Optional[List[str]] = typer.Option(None, "--commodity", "-c")) -> None:
    """Monthly seasonal index + YoY volatility -> reports/seasonality*.csv/png."""
    from farm.analysis import seasonality as S
    paths = get_paths()
    data = load_prices(paths)
    _banner_if_synthetic(data.sources)
    df = data.df if not commodity else data.df[data.df["commodity"].isin(commodity)]
    idx = S.seasonal_index(df)
    paths.reports.mkdir(exist_ok=True)
    idx.to_csv(paths.reports / "seasonality_index.csv", index=False)
    summ = S.summary(df)
    summ.to_csv(paths.reports / "seasonality_summary.csv", index=False)
    png = S.plot_small_multiples(idx, paths.reports / "seasonality.png",
                                 "SYNTHETIC DATA" if data.is_synthetic else "")
    agg = summ.groupby(["commodity", "variety"]).agg(
        markets=("market", "nunique"), peak=("peak_month", lambda s: s.mode().iat[0]),
        trough=("trough_month", lambda s: s.mode().iat[0]),
        peak_to_trough=("peak_to_trough", "median"), yoy_log_std=("yoy_log_std", "median")).reset_index()
    _show(agg, "Seasonality (median across markets)")
    console.print(f"wrote {png}, seasonality_index.csv, seasonality_summary.csv")


@app.command("harvest-dist")
def harvest_dist_cmd(
    crop: Optional[str] = typer.Option(None, help="crop key from crops.yaml"),
    month: Optional[int] = typer.Option(None, help="planting month 1-12"),
    day: int = typer.Option(1, help="planting day of month"),
    all_: bool = typer.Option(False, "--all", help="every enabled crop x allowed planting month"),
    include_multi_year: bool = typer.Option(False, "--include-multi-year",
                                            help="also list multi-year crops (annual price distribution)"),
) -> None:
    """Distribution of mandi price in the harvest window across past years."""
    from farm.analysis import harvest_dist as H
    from farm.analysis.common import local_markets
    paths = get_paths()
    data = load_prices(paths)
    _banner_if_synthetic(data.sources)
    cfg = load_crops(paths.config / "crops.yaml")
    mk = local_markets(load_markets(paths.config / "markets.yaml"))
    if all_ or not crop:
        t = H.table_all(data.df, cfg, mk, day=day, crops=[crop] if crop else None,
                        include_multi_year=include_multi_year)
        paths.reports.mkdir(exist_ok=True)
        t.to_csv(paths.reports / "harvest_dist.csv", index=False)
        cols = ["crop", "price_source", "plant_month", "harvest_from", "harvest_to", "n_years", "p10",
                "median", "p90", "breakeven", "frac_below_breakeven"]
        _show(t[cols], "Harvest-window price (Rs/quintal; coconut Rs/nut)", max_rows=300)
        console.print(f"wrote {paths.reports / 'harvest_dist.csv'}")
        return
    if month is None:
        raise typer.BadParameter("--month is required with --crop (or use --all)")
    d = H.distribution_any(data.df, cfg.crops[crop], mk, month, day, irrigation=cfg.irrigation,
                           pad=cfg.harvest_window_pad_days)
    console.print(d.row())
    _show(pd.DataFrame({"year": list(d.yearly), "harvest_price": list(d.yearly.values())}),
          "Per-year harvest-window median")


@app.command()
def simulate(
    start: Optional[str] = typer.Option(None, help="horizon start YYYY-MM-DD (default: 1st of next month)"),
    horizon_days: int = 365,
    max_share: float = typer.Option(0.40, help="max share of land-time for any one crop"),
    min_gap_days: int = typer.Option(14, help="min days between same-crop planting dates"),
    max_plots_per_batch: int = typer.Option(2, help="plots of one crop allowed on the same date"),
    labour_cap: float = typer.Option(3.0, help="max acres planted+harvesting per 14-day window"),
    risk_aversion: float = typer.Option(0.5, help="0 = pure expected value; 1 = rank by p10"),
    min_p10: float = typer.Option(0.0, help="p10 total-margin floor used to pick among restarts (Rs)"),
    restarts: int = 30,
    draws: int = 4000,
    yield_cv: float = 0.15,
    seed: int = 7,
    calendar: Optional[Path] = typer.Option(None, help="evaluate this CSV (plot,crop,plant) instead of optimising"),
    include_multi_year: bool = typer.Option(False, "--include-multi-year",
                                            help="let the optimiser plant multi-year crops (excluded by default)"),
    max_multi_year_share: Optional[float] = typer.Option(
        None, help="max share of acreage in multi-year crops (default: crops.yaml, 0.20)"),
) -> None:
    """Optimise a staggered planting calendar and bootstrap its margin."""
    from farm.analysis import simulate as SIM
    from farm.analysis.common import local_markets
    paths = get_paths()
    data = load_prices(paths)
    _banner_if_synthetic(data.sources)
    cfg = load_crops(paths.config / "crops.yaml")
    plots = load_plots(paths.config / "plots.yaml")
    mk = local_markets(load_markets(paths.config / "markets.yaml"))
    today = date.today()
    st = _parse_day(start) or (date(today.year + (today.month == 12), today.month % 12 + 1, 1))
    p = SIM.SimParams(start=st, horizon_days=horizon_days, max_share=max_share,
                      min_gap_days=min_gap_days, max_plots_per_batch=max_plots_per_batch,
                      labour_cap_acres=labour_cap, risk_aversion=risk_aversion, min_p10=min_p10,
                      restarts=restarts, n_draws=draws, yield_cv=yield_cv, seed=seed,
                      include_multi_year=include_multi_year, max_multi_year_share=max_multi_year_share)
    if calendar:
        m = SIM.evaluate_calendar(data.df, cfg, plots, mk, p, pd.read_csv(calendar))
        console.print_json(json.dumps(m))
        return
    res = SIM.optimise(data.df, cfg, plots, mk, p)
    files = SIM.save_result(res, paths.reports, data.is_synthetic)
    png = SIM.plot_calendar(res, p, paths.reports / "calendar.png",
                            "SYNTHETIC DATA" if data.is_synthetic else "")
    df = res.frame()
    mix = df.groupby("crop").agg(plantings=("plot", "size"), acres=("acres", "sum"),
                                 exp_margin=("exp_margin", "sum"),
                                 multi_year=("multi_year", "first")).reset_index()
    _show(mix.sort_values("exp_margin", ascending=False), "Crop mix")
    m = res.metrics
    console.print(f"Expected margin Rs {m['expected_margin']:,.0f} | p10 Rs {m['p10_margin']:,.0f} | "
                  f"P(loss) {m['prob_loss']:.1%} | max drawdown (mean) Rs {m['max_drawdown_mean']:,.0f}")
    console.print(f"wrote {files['csv']}, {files['json']}, {png}")


@app.command()
def crops(
    tier: Optional[List[str]] = typer.Option(None, "--tier", "-t", help="A, B or C (repeatable)"),
    category: Optional[List[str]] = typer.Option(None, "--category", "-c", help="e.g. vegetable, flower"),
    multi_year: Optional[bool] = typer.Option(None, "--multi-year/--sub-annual",
                                              help="only multi-year / only sub-annual crops"),
    sources: bool = typer.Option(False, "--sources", help="also show which fields are sourced"),
    markdown: bool = typer.Option(False, "--markdown", help="print a markdown table (for the README)"),
) -> None:
    """Print the crop catalog (config/crops.yaml)."""
    from farm.catalog import catalog_frame
    paths = get_paths()
    cfg = load_crops(paths.config / "crops.yaml")
    df = catalog_frame(cfg, tiers=tier, categories=category, multi_year=multi_year,
                       with_sources=sources)
    if markdown:
        from farm.analysis.report import md_table
        console.print(md_table(df), markup=False, highlight=False, soft_wrap=True)
        return
    t = Table(title=f"Crop catalog ({len(df)} crops)", show_lines=False)
    for c in df.columns:
        t.add_column(str(c), overflow="fold")
    for row in df.itertuples(index=False):
        t.add_row(*[str(v) for v in row])
    console.print(t)


@app.command()
def report() -> None:
    """Render reports/latest.md (runs `simulate` first if no plan exists)."""
    from farm.analysis.report import build_report
    paths = get_paths()
    data = load_prices(paths)
    _banner_if_synthetic(data.sources)
    plan_csv, plan_json = paths.reports / "plan.csv", paths.reports / "plan_summary.json"
    if not plan_csv.exists():
        console.print("no plan found; running `farm simulate` with defaults")
        simulate(start=None, horizon_days=365, max_share=0.40, min_gap_days=14, max_plots_per_batch=2,
                 labour_cap=3.0, risk_aversion=0.5, min_p10=0.0, restarts=30, draws=4000,
                 yield_cv=0.15, seed=7, calendar=None, include_multi_year=False,
                 max_multi_year_share=None)
    path = build_report(paths, data, load_crops(paths.config / "crops.yaml"),
                        load_markets(paths.config / "markets.yaml"), plan_csv, plan_json)
    console.print(f"wrote {path}")


if __name__ == "__main__":
    app()
