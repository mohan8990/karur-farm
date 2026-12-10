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


METHOD_HELP = ("harvest price model: empirical (history only) | forecast (backtested quantile "
               "forecast) | blend (50/50 mixture; default). Falls back to empirical where the "
               "harvest month is beyond the tested horizon or climatology was selected.")


def _check_method(method: str) -> str:
    if method not in ("empirical", "forecast", "blend"):
        raise typer.BadParameter("--method must be empirical, forecast or blend")
    return method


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
                               help="ceda (default, primary; also refreshes weather) | weather (Open-Meteo "
                                    "history only) | agmarknet (prints the captcha/CSV instructions)"),
    start: str = typer.Option("2015-01-01", help="first date (YYYY-MM-DD)"),
    end: Optional[str] = typer.Option(None, help="last date (default: today)"),
    commodity: Optional[List[str]] = typer.Option(None, "--commodity", "-c",
                                                  help="commodity key(s) from ceda_ids.yaml; default all"),
    workers: int = typer.Option(4, "--workers", "-w", help="concurrent CEDA requests (threads)"),
    rate: Optional[float] = typer.Option(None, "--rate",
                                         help="max CEDA requests per second across all workers (default 6)"),
    sleep: Optional[float] = typer.Option(None, "--sleep",
                                          help="DEPRECATED: seconds between requests; sets --rate 1/sleep"),
    weather: bool = typer.Option(True, "--weather/--no-weather",
                                 help="also fetch Open-Meteo weather history (cheap: ~35 requests)"),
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
            sleep_s=max(sleep or 0.75, 1.5), parse_only=parse_only, dry_run=dry_run,
            progress=lambda m: console.print(m), force_legacy=True)
        console.print_json(json.dumps(summary, default=str))
        return
    if source not in ("ceda", "weather"):
        raise typer.BadParameter("--source must be ceda, weather or agmarknet")
    if sleep is not None:
        console.print("--sleep is deprecated; use --rate (requests/second across all workers). "
                      f"Using --rate {1 / sleep if sleep > 0 else 0:g}.", style="yellow")
    if weather or source == "weather":
        from farm.ingest import weather as W
        try:
            ws = W.run_weather_ingest(paths, dry_run=dry_run, parse_only=parse_only,
                                      log_fn=lambda m: console.print(m, markup=False))
            if not dry_run and ws["failed"]:
                console.print(f"weather: {ws['failed']} chunk(s) failed; re-run to retry", style="yellow")
        except Exception as exc:  # noqa: BLE001 - weather must not block the price ingest
            console.print(f"weather ingest failed: {exc}", style="yellow", markup=False)
        if source == "weather":
            return
    from farm.ingest.ceda import run_ingest as ceda_ingest
    try:
        summary = ceda_ingest(
            paths, _parse_day(start), _parse_day(end) or date.today(), commodities=commodity,
            arrivals=arrivals, monthly=monthly, sleep_s=sleep, rate=rate, workers=workers,
            parse_only=parse_only, dry_run=dry_run, show_progress=not dry_run and not parse_only,
            progress=lambda m: console.print(m, markup=False))
    except KeyboardInterrupt:
        console.print("\nInterrupted. Every finished request is cached (atomic writes); run the same "
                      "command again to resume. Details: data/raw/ceda/last_ingest.json", style="yellow")
        raise typer.Exit(code=130)
    if not dry_run:
        console.print_json(json.dumps(summary, default=str))


@app.command("dev-synth")
def dev_synth(years: int = 10, seed: int = 42) -> None:
    """Generate SYNTHETIC price + weather data (no network) into data/parquet/synthetic/."""
    from farm.ingest.synth import generate
    paths = get_paths()
    counts = generate(paths, years=years, seed=seed)
    console.print(Panel(f"Wrote SYNTHETIC data for {len(counts)} commodities "
                        f"({sum(counts.values()):,} rows) to {paths.parquet / 'synthetic'}, and SYNTHETIC "
                        f"weather for every point in config/weather_points.yaml to "
                        f"{paths.parquet / 'synthetic' / 'weather'}.\n"
                        "These are NOT real prices or weather. Vegetable prices are coupled to weak synthetic "
                        "NE monsoons by an INVENTED rule (farm/ingest/synth.py).",
                        style="bold red", title="SYNTHETIC DATA"))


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
    from farm.pipeline import step_seasonality
    paths = get_paths()
    data = load_prices(paths)
    _banner_if_synthetic(data.sources)
    out = step_seasonality(paths, data, commodities=commodity)
    summ, png = out["summary"], out["files"][-1]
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
    method: str = typer.Option("blend", "--method", help=METHOD_HELP),
) -> None:
    """Distribution of mandi price in the harvest window across past years (optionally
    blended with the backtested forecast)."""
    _check_method(method)
    from farm.analysis import harvest_dist as H
    from farm.analysis.common import local_markets
    paths = get_paths()
    data = load_prices(paths)
    _banner_if_synthetic(data.sources)
    cfg = load_crops(paths.config / "crops.yaml")
    mk = local_markets(load_markets(paths.config / "markets.yaml"))
    if all_ or not crop:
        from farm.pipeline import step_harvest_dist
        t = step_harvest_dist(paths, data, include_multi_year=include_multi_year, day=day,
                              crops=[crop] if crop else None, method=method)["table"]
        cols = ["crop", "price_source", "plant_month", "harvest_from", "harvest_to", "n_years", "p10",
                "median", "p90", "breakeven", "frac_below_breakeven", "price_model"]
        _show(t[cols], "Harvest-window price (Rs/quintal; coconut Rs/nut)", max_rows=300)
        console.print(f"wrote {paths.reports / 'harvest_dist.csv'}")
        return
    if month is None:
        raise typer.BadParameter("--month is required with --crop (or use --all)")
    from farm.pipeline import load_forecast_source
    d = H.distribution_any(data.df, cfg.crops[crop], mk, month, day, irrigation=cfg.irrigation,
                           pad=cfg.harvest_window_pad_days, method=method,
                           forecast=load_forecast_source(paths, method),
                           plant_year=H.next_plant_date(month, day).year)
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
    method: str = typer.Option("blend", "--method", help=METHOD_HELP),
) -> None:
    """Optimise a staggered planting calendar and bootstrap its margin."""
    _check_method(method)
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
                      include_multi_year=include_multi_year, max_multi_year_share=max_multi_year_share,
                      price_method=method)
    if calendar:
        from farm.pipeline import load_forecast_source
        m = SIM.evaluate_calendar(data.df, cfg, plots, mk, p, pd.read_csv(calendar),
                                  forecast=load_forecast_source(paths, method))
        console.print_json(json.dumps(m))
        return
    from farm.pipeline import SimOptions, step_simulate
    out = step_simulate(paths, SimOptions(
        start=st, horizon_days=horizon_days, max_share=max_share, min_gap_days=min_gap_days,
        max_plots_per_batch=max_plots_per_batch, labour_cap=labour_cap,
        risk_aversion=risk_aversion, min_p10=min_p10, restarts=restarts, draws=draws,
        yield_cv=yield_cv, seed=seed, include_multi_year=include_multi_year,
        max_multi_year_share=max_multi_year_share, price_method=method), data)
    res = out["result"]
    files = {"csv": out["files"][0], "json": out["files"][1]}
    png = out["files"][2]
    df = res.frame()
    mix = df.groupby("crop").agg(plantings=("plot", "size"), acres=("acres", "sum"),
                                 exp_margin=("exp_margin", "sum"),
                                 multi_year=("multi_year", "first")).reset_index()
    _show(mix.sort_values("exp_margin", ascending=False), "Crop mix")
    m = res.metrics
    console.print(f"Expected margin Rs {m['expected_margin']:,.0f} | p10 Rs {m['p10_margin']:,.0f} | "
                  f"P(loss) {m['prob_loss']:.1%} | max drawdown (mean) Rs {m['max_drawdown_mean']:,.0f}")
    fu = m.get("forecast_usage", {})
    console.print(f"price method {method}: {fu.get('options_using_forecast', 0)} of "
                  f"{fu.get('options_checked', 0)} mandi-priced options used the forecast"
                  + ("" if fu.get("forecast_available") or method == "empirical"
                     else " (no reports/forecast_latest.parquet - run `farm forecast`)"))
    console.print(f"wrote {files['csv']}, {files['json']}, {png}")


@app.command()
def backtest(
    margin: Optional[float] = typer.Option(
        None, help="learned model must beat seasonal-naive pinball loss by this "
                   "(default: config/forecast.yaml, 0.05)"),
    min_origins: Optional[int] = typer.Option(
        None, help="... over at least this many backtest origin months (default: config/forecast.yaml, 24)"),
    max_train_rows: int = typer.Option(60_000, help="cap on pooled GBM training rows per fold"),
    max_folds: Optional[int] = typer.Option(None, help="only the most recent N folds"),
    no_weather: bool = typer.Option(False, "--no-weather",
                                    help="select models WITHOUT the weather/outlook features (overrides "
                                         "config/forecast.yaml forecast.use_weather)"),
    compare: bool = typer.Option(True, "--compare/--no-compare",
                                 help="also score the other feature set (weather vs no-weather table)"),
) -> None:
    """Rolling-origin backtest of climatology / seasonal-naive / GBM / ridge forecasts and
    automatic model selection -> reports/forecast_backtest.{parquet,md}, forecast_selection.json,
    forecast_weather_comparison.parquet."""
    from farm.config import load_forecast_settings
    from farm.forecast.backtest import BacktestConfig, headline, verdict, weather_headline
    from farm.pipeline import commodity_categories, step_backtest
    paths = get_paths()
    data = load_prices(paths)
    _banner_if_synthetic(data.sources)
    fs = load_forecast_settings(paths)
    out = step_backtest(paths, data, BacktestConfig(margin=fs.margin if margin is None else margin,
                                                    min_origins=fs.min_origins if min_origins is None
                                                    else min_origins, horizons=fs.horizons,
                                                    max_train_rows=max_train_rows, max_folds=max_folds,
                                                    compare_weather=compare),
                        log=lambda m: console.print(m, markup=False),
                        use_weather=False if no_weather else None)
    res = out["result"]
    hl = headline(res)
    if not hl.empty:
        h2 = hl.reset_index()
        h2.columns = ["model"] + [f"h{c}" for c in hl.columns]
        _show(h2, "Chosen model: number of commodities per horizon")
    for c in ("onion", "tomato", "paddy", "turmeric"):
        ch = res.selection.get("choices", {}).get(c)
        if ch:
            console.print(f"[bold]{c}[/bold]: {verdict(ch)}")
    console.print(f"selection used weather features: {out['use_weather']} (weather data: {out['weather_source']})")
    for line in weather_headline(res.weather_comparison, commodity_categories(paths))[:4]:
        console.print(f"  {line}", markup=False)
    console.print(f"{out['folds']} folds in {out['backtest_seconds']:.0f}s; wrote "
                  + ", ".join(Path(f).name for f in out["files"]))


@app.command()
def forecast(
    crop: Optional[List[str]] = typer.Option(None, "--crop", help="crop key(s); default all mandi-priced crops"),
    origin: Optional[str] = typer.Option(None, help="forecast origin YYYY-MM (default: last month with data)"),
) -> None:
    """q10/q50/q90 price for the next 1-9 months from the origin, using the backtest's model
    choice -> reports/forecast_latest.{parquet,md}. Prints a STALENESS warning."""
    from farm.pipeline import step_forecast
    paths = get_paths()
    data = load_prices(paths)
    _banner_if_synthetic(data.sources)
    out = step_forecast(paths, data, origin=origin, crops=crop)
    console.print(Panel(out["staleness"], style="bold yellow", title="STALENESS"), markup=False)
    if not out["selection_found"]:
        console.print("no reports/forecast_selection.json: every horizon uses climatology. "
                      "Run `farm backtest` first.", style="yellow")
    t = out["result"].table
    if len(t):
        v = t[(t["kind"] == "from_origin") & (t["scope"] == "local")]
        v = v[["crop", "horizon", "target_month", "model", "q10", "q50", "q90", "label"]].copy()
        v["target_month"] = v["target_month"].dt.strftime("%Y-%m")
        _show(v, "Forecast from the origin (scope: local market basket; Rs/quintal)", max_rows=60)
    console.print("wrote " + ", ".join(out["files"]))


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
                 max_multi_year_share=None, method="blend")
    path = build_report(paths, data, load_crops(paths.config / "crops.yaml"),
                        load_markets(paths.config / "markets.yaml"), plan_csv, plan_json)
    console.print(f"wrote {path}")


@app.command()
def refresh(
    skip_ingest: bool = typer.Option(False, "--skip-ingest",
                                     help="no network: re-model the data already on disk"),
    profile: str = typer.Option("quick", "--profile", "-p",
                                help="ingest plan: quick (5 core districts, tier A/B, prices only, "
                                     "+ monthly history, Nashik onion) | full (~17.5k requests)"),
    full: bool = typer.Option(False, "--full", help="ignore the raw cache and fetch every chunk again"),
    yes: bool = typer.Option(False, "--yes", "-y", help="do not ask before a full-profile ingest"),
    ingest_start: str = typer.Option("2015-01-01", help="first date of the daily ingest"),
    workers: int = typer.Option(4, "--workers", "-w", help="concurrent CEDA requests (threads)"),
    rate: Optional[float] = typer.Option(None, "--rate",
                                         help="max CEDA requests per second across all workers (default 6)"),
    sleep: Optional[float] = typer.Option(None, "--sleep",
                                          help="DEPRECATED: seconds between CEDA requests; sets --rate 1/sleep"),
    weather_ingest: bool = typer.Option(True, "--weather-ingest/--no-weather-ingest",
                                        help="refresh the Open-Meteo weather history (current year only)"),
    recent_days: int = typer.Option(400, help="re-fetch cached chunks ending within this many days "
                                              "(CEDA lags ~13 months, so last year's chunk is still filling)"),
    include_synthetic: str = typer.Option("auto", help="build-db: auto | yes | no"),
    # --- the `farm simulate` flags (same names and defaults) ---
    start: Optional[str] = typer.Option(None, help="plan horizon start YYYY-MM-DD (default: 1st of next month)"),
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
    include_multi_year: bool = typer.Option(False, "--include-multi-year",
                                            help="harvest-dist + simulate: include multi-year crops"),
    max_multi_year_share: Optional[float] = typer.Option(
        None, help="max share of acreage in multi-year crops (default: crops.yaml, 0.20)"),
    method: str = typer.Option("blend", "--method", help=METHOD_HELP),
    skip_backtest: bool = typer.Option(False, "--skip-backtest",
                                       help="skip the forecast backtest (slowest step); reuse the "
                                            "last reports/forecast_selection.json"),
) -> None:
    """Rebuild everything: ingest (incremental) -> build-db -> seasonality -> backtest ->
    forecast -> harvest-dist -> simulate -> report. Writes reports/refresh_status.json
    (see `farm status`).

    Exit code 0 = OK, 1 = a modelling step failed, 2 = the ingest failed (e.g. no network)
    but the model was rebuilt from the data already on disk."""
    from farm.pipeline import RefreshOptions, SimOptions, run_refresh
    if profile not in ("quick", "full"):
        raise typer.BadParameter("--profile must be quick or full")
    opts = RefreshOptions(
        skip_ingest=skip_ingest, profile=profile, full_refetch=full,
        ingest_start=_parse_day(ingest_start), rate=rate, workers=workers, sleep_s=sleep,
        weather=weather_ingest, show_progress=True, recent_days=recent_days,
        include_synthetic=include_synthetic, skip_backtest=skip_backtest,
        sim=SimOptions(start=_parse_day(start), horizon_days=horizon_days, max_share=max_share,
                       min_gap_days=min_gap_days, max_plots_per_batch=max_plots_per_batch,
                       labour_cap=labour_cap, risk_aversion=risk_aversion, min_p10=min_p10,
                       restarts=restarts, draws=draws, yield_cv=yield_cv, seed=seed,
                       include_multi_year=include_multi_year,
                       max_multi_year_share=max_multi_year_share, price_method=_check_method(method)))

    def log(msg: str) -> None:
        if msg.startswith("===="):
            console.rule(f"[bold]{msg.strip('= ')}[/bold]")
        elif msg.startswith("WARNING"):
            console.print(msg, style="yellow", markup=False)
        else:
            console.print(msg, markup=False, highlight=False)

    def confirm(plan: dict) -> bool:
        return typer.confirm(f"Fetch {plan['requests_not_cached']:,} requests from CEDA "
                             f"(~{plan['estimated_minutes']} min with {plan['workers']} workers)?", default=False)

    if sleep is not None:
        console.print("--sleep is deprecated; use --rate (requests/second across all workers).", style="yellow")
    try:
        status = run_refresh(get_paths(), opts, log=log, confirm=None if yes else confirm)
    except KeyboardInterrupt:
        console.print("\nInterrupted. The CEDA cache is consistent (atomic writes); re-run `farm refresh` "
                      "to resume where it stopped.", style="yellow")
        raise typer.Exit(code=130)
    _print_status(status)
    if not status["ok"]:
        raise typer.Exit(code=1)
    if any(s["step"] == "ingest" and s["status"] == "error" for s in status["steps"]):
        raise typer.Exit(code=2)     # modelled the old data, but the ingest failed


def _print_status(st: dict) -> None:
    ds = st.get("data") or {}
    src = st.get("data_source", "none")
    if src in ("synthetic", "mixed"):
        console.print(Panel(f"[bold]{SYNTH_BANNER}[/bold]", style="bold red", title="SYNTHETIC DATA"))
    else:
        console.print(Panel(f"data: {src}; latest date {st.get('latest_data_date')}; "
                            f"{ds.get('rows', 0):,} daily rows, {ds.get('rows_monthly', 0):,} monthly rows",
                            style="green" if src == "real" else "yellow"))
    t = Table(title=f"refresh {st.get('started_at')} -> {st.get('finished_at')} "
                    f"({st.get('seconds')}s) {'OK' if st.get('ok') else 'FAILED'}")
    for c in ("step", "status", "seconds", "details"):
        t.add_column(c, overflow="fold")
    for r in st.get("steps", []):
        det = r.get("error") or r.get("reason") or ""
        d = r.get("details") or {}
        if not det and d:
            keep = {k: v for k, v in d.items() if k not in ("files", "metrics", "by_source", "plan")
                    and not isinstance(v, (dict, list))}
            m = d.get("metrics")
            if m:
                keep.update(expected_margin=f"{m['expected_margin']:,.0f}", p10=f"{m['p10_margin']:,.0f}",
                            p_loss=f"{m['prob_loss']:.1%}")
            if "plan" in d:
                keep.update(to_fetch=d["plan"].get("requests_not_cached"))
            det = ", ".join(f"{k}={v}" for k, v in keep.items())
        style = {"ok": "green", "error": "red", "skipped": "yellow"}.get(r.get("status"), "")
        t.add_row(r.get("step", ""), f"[{style}]{r.get('status')}[/{style}]" if style else str(r.get("status")),
                  f"{r.get('seconds', 0):.1f}", det)
    console.print(t)
    rc = st.get("row_counts") or {}
    console.print("rows: " + ", ".join(f"{k} {v:,}" for k, v in rc.items()))
    for w in st.get("warnings", []):
        console.print(f"WARNING: {w}", style="yellow", markup=False)


@app.command()
def status(as_json: bool = typer.Option(False, "--json", help="print the raw JSON")) -> None:
    """Show reports/refresh_status.json (written by `farm refresh`)."""
    from farm.pipeline import data_status, read_status, status_path
    paths = get_paths()
    st = read_status(paths)
    if st is None:
        console.print(f"no {status_path(paths)} yet - run `farm refresh` (or `farm refresh --skip-ingest`)")
        ds = data_status(paths)
        console.print(f"database: {ds['data_source']}, {ds['rows']:,} rows, latest {ds['latest_date']}")
        raise typer.Exit(code=1)
    if as_json:
        console.print_json(json.dumps(st, default=str))
        return
    _print_status(st)


@app.command()
def serve(port: int = typer.Option(8787, help="port for the web app"),
          host: str = typer.Option("127.0.0.1", help="interface to listen on (0.0.0.0 = your LAN too; "
                                                     "there is no login, so only on a trusted network)"),
          no_browser: bool = typer.Option(False, "--no-browser", help="do not open a browser")) -> None:
    """Launch the web app (FastAPI + the built React UI) at http://localhost:8787
    (needs `uv sync --extra web`)."""
    try:
        import fastapi  # noqa: F401
        import multipart  # noqa: F401  (python-multipart, for uploads)
        import uvicorn  # noqa: F401
    except ImportError:
        console.print("The web app needs the optional `web` extra: `uv sync --extra web` "
                      "(or `pip install -e '.[web]'`).", style="red")
        raise typer.Exit(code=1)
    from farm.web.app import serve as _serve
    _serve(host=host, port=port, open_browser=not no_browser)


@app.command()
def ui(port: int = typer.Option(8501, help="port for the local web UI"),
       headless: bool = typer.Option(False, help="do not open a browser")) -> None:
    """LEGACY Streamlit UI (needs `uv sync --extra ui`); `farm serve` is the primary web app."""
    import subprocess
    import sys
    try:
        import streamlit  # noqa: F401
        import plotly  # noqa: F401
    except ImportError:
        console.print("The UI needs the optional `ui` extra: `uv sync --extra ui` "
                      "(or `pip install -e '.[ui]'`).", style="red")
        raise typer.Exit(code=1)
    app_path = Path(__file__).resolve().parent / "ui" / "app.py"
    cmd = [sys.executable, "-m", "streamlit", "run", str(app_path), "--server.port", str(port),
           "--browser.gatherUsageStats", "false"]
    if headless:
        cmd += ["--server.headless", "true"]
    raise typer.Exit(code=subprocess.call(cmd))


if __name__ == "__main__":
    app()
