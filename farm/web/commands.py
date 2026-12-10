"""The CLI commands as background jobs. Each function calls the same pipeline step the CLI
calls (``farm.pipeline.step_*`` / ``run_refresh``); ``args`` mirror the CLI flags.

Every command is documented in :data:`COMMANDS` (shown in the UI next to its button).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from farm.config import Paths
from farm.web.jobs import JobContext, JobManager


def _day(v: Any) -> date | None:
    if v in (None, ""):
        return None
    return v if isinstance(v, date) else datetime.strptime(str(v)[:10], "%Y-%m-%d").date()


def _bool(v: Any, default: bool = False) -> bool:
    if v is None:
        return default
    if isinstance(v, str):
        return v.lower() in ("1", "true", "yes", "on")
    return bool(v)


def _opt_float(v: Any) -> float | None:
    return None if v in (None, "") else float(v)


def sim_options(a: dict):
    """SimOptions from request args (same names and defaults as `farm simulate`)."""
    from farm.pipeline import SimOptions
    method = a.get("method", a.get("price_method", "blend"))
    if method not in ("empirical", "forecast", "blend"):
        raise ValueError("method must be empirical, forecast or blend")
    o = SimOptions(
        start=_day(a.get("start")), horizon_days=int(a.get("horizon_days", 365)),
        max_share=float(a.get("max_share", 0.40)), min_gap_days=int(a.get("min_gap_days", 14)),
        max_plots_per_batch=int(a.get("max_plots_per_batch", 2)), labour_cap=float(a.get("labour_cap", 3.0)),
        risk_aversion=float(a.get("risk_aversion", 0.5)), min_p10=float(a.get("min_p10", 0.0)),
        restarts=int(a.get("restarts", 30)), draws=int(a.get("draws", 4000)),
        yield_cv=float(a.get("yield_cv", 0.15)), seed=int(a.get("seed", 7)),
        include_multi_year=_bool(a.get("include_multi_year")),
        max_multi_year_share=_opt_float(a.get("max_multi_year_share")), price_method=method)
    if not 0 < o.max_share <= 1:
        raise ValueError("max_share must be in (0, 1]")
    if o.labour_cap <= 0:
        raise ValueError("labour_cap must be > 0")
    if not 0 <= o.risk_aversion <= 1:
        raise ValueError("risk_aversion must be between 0 and 1")
    if not 1 <= o.restarts <= 200:
        raise ValueError("restarts must be between 1 and 200")
    if not 100 <= o.draws <= 20000:
        raise ValueError("draws must be between 100 and 20000")
    return o


def _refresh_opts(a: dict):
    from farm.pipeline import RefreshOptions
    profile = a.get("profile", "quick")
    if profile not in ("quick", "full"):
        raise ValueError("profile must be quick or full")
    return RefreshOptions(
        skip_ingest=_bool(a.get("skip_ingest")), profile=profile, full_refetch=_bool(a.get("full_refetch")),
        ingest_start=_day(a.get("ingest_start")) or date(2015, 1, 1), rate=_opt_float(a.get("rate")),
        workers=int(a.get("workers", 4)), weather=_bool(a.get("weather_ingest"), True),
        include_synthetic=a.get("include_synthetic", "auto"), skip_backtest=_bool(a.get("skip_backtest")),
        recent_days=int(a["recent_days"]) if a.get("recent_days") not in (None, "") else None,
        sim=sim_options(a.get("sim") or a))


def register_all(jm: JobManager, paths: Paths, store) -> None:
    from farm.db import load_prices

    def data():
        return load_prices(paths)

    # ------------------------------------------------------------------ refresh
    def refresh(a: dict, ctx: JobContext):
        from farm.pipeline import run_refresh
        opts = _refresh_opts(a)
        st = run_refresh(paths, opts, log=ctx.emit, confirm=None, stop=ctx.stop)
        return {"ok": st["ok"], "seconds": st["seconds"], "warnings": st["warnings"],
                "steps": [{k: s.get(k) for k in ("step", "status", "seconds", "error", "reason")}
                          for s in st["steps"]]}

    # ------------------------------------------------------------------ ingest
    def ingest(a: dict, ctx: JobContext):
        from farm.pipeline import step_ingest, step_weather
        source = a.get("source", "ceda")
        opts = _refresh_opts({**a, "skip_ingest": False})
        out: dict = {"source": source}
        if source == "ceda":
            out["ceda"] = step_ingest(paths, opts, ctx.emit, None, None, ctx.stop)
            out["ceda"].pop("status", None)
        elif source != "weather":
            raise ValueError("source must be ceda or weather (use the upload box for CSV exports)")
        if (source == "weather" or _bool(a.get("weather_ingest"), True)) and not ctx.stop.is_set():
            try:
                out["weather"] = step_weather(paths, opts, ctx.emit)
            except Exception as exc:  # noqa: BLE001 - weather is optional, as in the CLI
                if source == "weather":
                    raise
                ctx.emit(f"WARNING: weather ingest failed: {exc}")
                out["weather"] = {"status": "error", "error": str(exc)}
        if _bool(a.get("rebuild")) and not ctx.stop.is_set():
            from farm.pipeline import step_build_db
            ctx.log("rebuilding data/karur.duckdb ...")
            out["build_db"] = step_build_db(paths, a.get("include_synthetic", "auto"))
        return out

    # ------------------------------------------------------------------ single steps
    def build_db(a: dict, ctx: JobContext):
        from farm.pipeline import step_build_db
        inc = a.get("include_synthetic", "auto")
        if inc not in ("auto", "yes", "no"):
            raise ValueError("include_synthetic must be auto, yes or no")
        ctx.log(f"building {paths.duckdb} (include_synthetic={inc}) ...")
        info = step_build_db(paths, inc)
        ctx.log(f"{info['rows']:,} rows {info['from']} .. {info['to']}; by source {info['by_source']}")
        return info

    def seasonality(a: dict, ctx: JobContext):
        from farm.pipeline import step_seasonality
        ctx.log("seasonal index + YoY volatility for every commodity ...")
        out = step_seasonality(paths, data(), commodities=a.get("commodities") or None)
        ctx.log(f"{out['series']} series; wrote " + ", ".join(out["files"]))
        return {k: v for k, v in out.items() if k != "summary"}

    def harvest_dist(a: dict, ctx: JobContext):
        from farm.pipeline import step_harvest_dist
        method = a.get("method", "blend")
        ctx.log(f"harvest-window distributions, method {method} ...")
        out = step_harvest_dist(paths, data(), include_multi_year=_bool(a.get("include_multi_year")),
                                day=int(a.get("day", 1)), method=method)
        ctx.log(f"{out['rows']} rows for {out['crops']} crops; {out['rows_using_forecast']} used the forecast")
        return {k: v for k, v in out.items() if k != "table"}

    def backtest(a: dict, ctx: JobContext):
        from farm.config import load_forecast_settings
        from farm.forecast.backtest import BacktestConfig
        from farm.pipeline import step_backtest
        fs = load_forecast_settings(paths)
        cfg = BacktestConfig(margin=float(a.get("margin", fs.margin)),
                             min_origins=int(a.get("min_origins", fs.min_origins)), horizons=fs.horizons,
                             max_train_rows=int(a.get("max_train_rows", 60_000)),
                             max_folds=int(a["max_folds"]) if a.get("max_folds") not in (None, "") else None,
                             compare_weather=_bool(a.get("compare"), True))
        use_weather = None if a.get("use_weather") in (None, "") else _bool(a.get("use_weather"))
        out = step_backtest(paths, data(), cfg, log=ctx.log, use_weather=use_weather)
        out.pop("result", None)
        ctx.log(f"{out['folds']} folds in {out['backtest_seconds']:.0f}s; selection used weather: "
                f"{out['use_weather']}")
        return out

    def forecast(a: dict, ctx: JobContext):
        from farm.pipeline import step_forecast
        ctx.log("fitting the selected models up to the origin and forecasting 1-9 months ...")
        out = step_forecast(paths, data(), origin=a.get("origin") or None, crops=a.get("crops") or None)
        out.pop("result", None)
        ctx.log(out["staleness"])
        return out

    def simulate(a: dict, ctx: JobContext):
        from farm.analysis import simulate as SIM
        from farm.pipeline import load_forecast_source
        from farm.web.services import save_run
        o = sim_options(a)
        p = o.params()
        d = data()
        cfg, plots, mk = store.crops(), store.plots(), store.markets()
        ctx.log(f"optimising {p.horizon_days} days from {p.start}: max share {p.max_share}, labour cap "
                f"{p.labour_cap_acres} acres/14 d, stagger {p.min_gap_days} d, risk aversion {p.risk_aversion}, "
                f"{p.restarts} restarts, {p.n_draws} draws, method {p.price_method}"
                + (", multi-year ON" if p.include_multi_year else ""))
        res = SIM.optimise(d.df, cfg, plots, mk, p, forecast=load_forecast_source(paths, p.price_method))
        ctx.check()
        save = _bool(a.get("save"), True)
        if save:
            SIM.save_result(res, paths.reports, d.is_synthetic)
            SIM.plot_calendar(res, p, paths.reports / "calendar.png", "SYNTHETIC DATA" if d.is_synthetic else "")
            ctx.log("saved as the current plan: reports/plan.csv, plan_summary.json, calendar.png")
        rid = save_run(paths, res, p, d.is_synthetic, save, ctx.job.id, a.get("label", ""))
        m = res.metrics
        ctx.log(f"expected margin Rs {m['expected_margin']:,.0f} | p10 Rs {m['p10_margin']:,.0f} | "
                f"P(loss) {m['prob_loss']:.1%} | {m['n_plantings']} plantings")
        return {"run_id": rid, "saved_as_current": save,
                "metrics": {k: v for k, v in m.items() if k != "forecast_usage"}}

    def report(a: dict, ctx: JobContext):
        from farm.pipeline import step_report
        if not (paths.reports / "plan.csv").exists():
            raise RuntimeError("no reports/plan.csv yet - run the optimiser (simulate) first")
        out = step_report(paths, data())
        ctx.log("wrote " + ", ".join(out["files"]))
        return out

    def dev_synth(a: dict, ctx: JobContext):
        from farm.ingest.synth import generate
        from farm.pipeline import step_build_db
        ctx.log("writing SYNTHETIC prices + weather (NOT real data) ...")
        counts = generate(paths, years=int(a.get("years", 10)), seed=int(a.get("seed", 42)))
        ctx.log(f"{len(counts)} commodities, {sum(counts.values()):,} rows -> data/parquet/synthetic/")
        out = {"commodities": len(counts), "rows": sum(counts.values())}
        if _bool(a.get("rebuild"), True):
            out["build_db"] = step_build_db(paths, "auto")
            ctx.log(f"rebuilt the database: {out['build_db']['rows']:,} rows")
        return out

    for name, fn, desc in (
        ("refresh", refresh, "Rebuild everything: ingest -> build-db -> seasonality -> backtest -> forecast "
                             "-> harvest-dist -> simulate -> report (`farm refresh`)."),
        ("ingest", ingest, "Fetch prices from the CEDA mirror (quick/full profile, incremental) and/or the "
                           "Open-Meteo weather history (`farm ingest`)."),
        ("build-db", build_db, "Rebuild data/karur.duckdb from every Parquet file (`farm build-db`)."),
        ("seasonality", seasonality, "Monthly seasonal index and year-over-year volatility (`farm seasonality`)."),
        ("harvest-dist", harvest_dist, "Harvest-window price distribution for every crop x planting month "
                                       "(`farm harvest-dist --all`)."),
        ("backtest", backtest, "Rolling-origin backtest of the forecast models + model selection "
                               "(`farm backtest`)."),
        ("forecast", forecast, "q10/q50/q90 prices 1-9 months from the last month with data (`farm forecast`)."),
        ("simulate", simulate, "Optimise the planting calendar and bootstrap its margin (`farm simulate`)."),
        ("report", report, "Write reports/latest.md (`farm report`)."),
        ("dev-synth", dev_synth, "Generate SYNTHETIC development data and rebuild the database "
                                 "(`farm dev-synth` + `farm build-db`)."),
    ):
        jm.register(name, fn, desc)
