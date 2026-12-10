"""`farm refresh`: one call that rebuilds everything, plus the status file it leaves behind.

Steps, in order (each timed and recorded in ``reports/refresh_status.json``):

1. ingest       CEDA, incremental (cached chunks are reused; chunks ending within
                ``recent_days`` of today are fetched again; ``full_refetch`` ignores the cache),
                concurrent (``workers`` threads, ``rate`` req/s global); then the Open-Meteo
                weather history (current-year chunk only; a failure is a warning)
2. build-db     data/karur.duckdb
3. seasonality  reports/seasonality*.csv + seasonality.png
4. backtest     rolling-origin forecast backtest + model selection:
                reports/forecast_backtest.parquet/.md, forecast_selection.json
                (``skip_backtest`` keeps the previous selection; it is the slowest step)
5. forecast     reports/forecast_latest.parquet/.md (with the STALENESS label)
6. harvest-dist reports/harvest_dist.csv (every enabled crop x planting month;
                ``--method empirical|forecast|blend``)
7. simulate     reports/plan.csv, plan_summary.json, calendar.png (same ``--method``)
8. report       reports/latest.md

The CLI (``farm refresh``) and the Streamlit UI call :func:`run_refresh`; the
standalone commands (``farm seasonality`` ...) call the same ``step_*`` functions.
"""

from __future__ import annotations

import json
import threading
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

import duckdb

from farm.config import Paths, load_crops, load_markets, load_plots
from farm.db import SYNTHETIC_SOURCE, build_db, load_prices

STATUS_FILE = "refresh_status.json"
STEPS = ("ingest", "build-db", "seasonality", "backtest", "forecast", "harvest-dist", "simulate", "report")
#: warn when the newest price is older than this (CEDA itself lags ~13 months)
STALE_DAYS = 450

Log = Callable[[str], None]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def default_plan_start(today: date | None = None) -> date:
    """1st of next month (the `farm simulate` default)."""
    t = today or date.today()
    return date(t.year + (t.month == 12), t.month % 12 + 1, 1)


# --------------------------------------------------------------------------
# Options
# --------------------------------------------------------------------------


@dataclass
class SimOptions:
    """The `farm simulate` flags (same names and defaults)."""

    start: Optional[date] = None
    horizon_days: int = 365
    max_share: float = 0.40
    min_gap_days: int = 14
    max_plots_per_batch: int = 2
    labour_cap: float = 3.0
    risk_aversion: float = 0.5
    min_p10: float = 0.0
    restarts: int = 30
    draws: int = 4000
    yield_cv: float = 0.15
    seed: int = 7
    include_multi_year: bool = False
    max_multi_year_share: Optional[float] = None
    price_method: str = "blend"        # empirical | forecast | blend

    def params(self):
        from farm.analysis.simulate import SimParams
        return SimParams(
            start=self.start or default_plan_start(), horizon_days=self.horizon_days,
            max_share=self.max_share, min_gap_days=self.min_gap_days,
            max_plots_per_batch=self.max_plots_per_batch, labour_cap_acres=self.labour_cap,
            risk_aversion=self.risk_aversion, min_p10=self.min_p10, restarts=self.restarts,
            n_draws=self.draws, yield_cv=self.yield_cv, seed=self.seed,
            include_multi_year=self.include_multi_year,
            max_multi_year_share=self.max_multi_year_share, price_method=self.price_method)


@dataclass
class RefreshOptions:
    skip_ingest: bool = False
    profile: str = "quick"              # quick | full
    full_refetch: bool = False          # ignore the raw cache entirely
    ingest_start: date = date(2015, 1, 1)
    ingest_end: Optional[date] = None   # default today
    rate: Optional[float] = None        # CEDA requests/second across all workers (default 6)
    workers: int = 4                    # CEDA fetch threads
    sleep_s: Optional[float] = None     # DEPRECATED: --sleep; rate = 1/sleep when rate is unset
    weather: bool = True                # also refresh Open-Meteo weather history (current year)
    show_progress: bool = False         # rich progress bar for the CEDA fetch (CLI)
    recent_days: Optional[int] = None   # default ceda.REFRESH_RECENT_DAYS
    include_synthetic: str = "auto"
    skip_backtest: bool = False         # keep reports/forecast_selection.json from the last run
    sim: SimOptions = field(default_factory=SimOptions)


# --------------------------------------------------------------------------
# Steps (shared with the standalone CLI commands)
# --------------------------------------------------------------------------


def step_build_db(paths: Paths, include_synthetic: str = "auto") -> dict:
    info = build_db(paths, include_synthetic=include_synthetic)
    return {k: (str(v) if isinstance(v, (date, datetime)) else v) for k, v in info.items()}


def step_seasonality(paths: Paths, data=None, commodities: list[str] | None = None) -> dict:
    from farm.analysis import seasonality as S
    data = data or load_prices(paths)
    df = data.df if not commodities else data.df[data.df["commodity"].isin(commodities)]
    idx = S.seasonal_index(df)
    paths.reports.mkdir(exist_ok=True)
    idx.to_csv(paths.reports / "seasonality_index.csv", index=False)
    summ = S.summary(df)
    summ.to_csv(paths.reports / "seasonality_summary.csv", index=False)
    png = S.plot_small_multiples(idx, paths.reports / "seasonality.png",
                                 "SYNTHETIC DATA" if data.is_synthetic else "")
    return {"index_rows": len(idx), "series": int(len(summ)), "summary": summ,
            "files": [str(paths.reports / "seasonality_index.csv"),
                      str(paths.reports / "seasonality_summary.csv"), str(png)]}


def commodity_categories(paths: Paths) -> dict[str, str]:
    """commodity key -> crop category (first crop that uses it), for report grouping."""
    out: dict[str, str] = {}
    for c in load_crops(paths.config / "crops.yaml").crops.values():
        if c.commodity and c.commodity not in out:
            out[c.commodity] = c.category
    return out


def step_backtest(paths: Paths, data=None, cfg=None, log: Log = lambda m: None,
                  use_weather: bool | None = None) -> dict:
    """Rolling-origin backtest of every forecast model + automatic model selection.

    ``use_weather`` (default: config/forecast.yaml ``forecast.use_weather``) picks the
    feature set used for selection; the other set is scored too for the comparison.
    Without ``cfg`` the selection rule (margin, min_origins, horizons) comes from
    config/forecast.yaml."""
    from dataclasses import replace as dc_replace

    from farm.config import load_forecast_settings
    from farm.forecast.backtest import BacktestConfig, headline, run_backtest, weather_headline, write_reports
    from farm.forecast.features import load_weather_inputs
    from farm.forecast.series import build_panel
    data = data or load_prices(paths)
    panel, bench = build_panel(paths, data)
    fs = load_forecast_settings(paths)
    cfg = cfg or BacktestConfig(margin=fs.margin, min_origins=fs.min_origins, horizons=fs.horizons)
    if use_weather is None:
        use_weather = fs.use_weather if cfg.use_weather else False
    cfg = dc_replace(cfg, use_weather=use_weather)
    wx = load_weather_inputs(paths)
    res = run_backtest(panel, bench, cfg, log=log, weather=wx)
    cats = commodity_categories(paths)
    files = write_reports(res, paths.reports, data.is_synthetic, cats)
    hl = headline(res)
    winners = {int(h): hl[h].idxmax() for h in hl.columns} if not hl.empty else {}
    return {"series": int(panel.groupby(["commodity", "scope"]).ngroups) if len(panel) else 0,
            "folds": len(res.folds), "backtest_seconds": res.seconds,
            "rows_scored": int(len(res.preds)), "winner_by_horizon": winners,
            "use_weather": use_weather, "weather_source": res.weather_source,
            "weather_coverage": res.weather_coverage,
            "weather_headline": weather_headline(res.weather_comparison, cats)[:3],
            "files": [str(f) for f in files], "result": res}


def step_forecast(paths: Paths, data=None, origin: str | None = None,
                  crops: list[str] | None = None) -> dict:
    """reports/forecast_latest.parquet/.md from the backtest's model selection."""
    from farm.forecast.predict import load_selection, run_forecast, staleness_text, write_forecast
    from farm.forecast.series import build_panel
    data = data or load_prices(paths)
    cfg = load_crops(paths.config / "crops.yaml")
    from farm.forecast.features import load_weather_inputs
    panel, bench = build_panel(paths, data)
    sel = load_selection(paths.reports)
    res = run_forecast(panel, bench, cfg, sel, origin=origin, crops=crops, weather=load_weather_inputs(paths))
    files = write_forecast(res, paths.reports, data.is_synthetic)
    t = res.table
    fo = t[t["kind"] == "from_origin"] if len(t) else t
    return {"origin": f"{res.origin:%Y-%m}", "lag_months": res.lag_months,
            "staleness": staleness_text(res), "selection_found": sel is not None,
            "rows": int(len(t)), "crop_status": (t["crop_status"].iat[0] if len(t) else None),
            "models_used": (fo["model"].value_counts().to_dict() if len(fo) else {}),
            "files": [str(f) for f in files], "result": res}


def load_forecast_source(paths: Paths, method: str):
    """The ForecastSource for harvest-dist/simulate, or None (method empirical / no forecast)."""
    if method == "empirical":
        return None
    from farm.forecast.integrate import ForecastSource
    return ForecastSource.load(paths.reports)


def step_harvest_dist(paths: Paths, data=None, include_multi_year: bool = False, day: int = 1,
                      crops: list[str] | None = None, method: str = "blend",
                      start: date | None = None) -> dict:
    from farm.analysis import harvest_dist as H
    from farm.analysis.common import local_markets
    data = data or load_prices(paths)
    cfg = load_crops(paths.config / "crops.yaml")
    mk = local_markets(load_markets(paths.config / "markets.yaml"))
    fc = load_forecast_source(paths, method)
    t = H.table_all(data.df, cfg, mk, day=day, crops=crops, include_multi_year=include_multi_year,
                    method=method, forecast=fc, start=start or default_plan_start())
    paths.reports.mkdir(exist_ok=True)
    out = paths.reports / "harvest_dist.csv"
    t.to_csv(out, index=False)
    used = int(t["price_model"].str.startswith(("blend", "forecast")).sum()) if len(t) else 0
    return {"rows": len(t), "crops": int(t["crop"].nunique()) if len(t) else 0, "table": t,
            "method": method, "forecast_available": fc is not None, "rows_using_forecast": used,
            "files": [str(out)]}


def step_simulate(paths: Paths, opts: SimOptions, data=None) -> dict:
    from farm.analysis import simulate as SIM
    from farm.analysis.common import local_markets
    data = data or load_prices(paths)
    cfg = load_crops(paths.config / "crops.yaml")
    plots = load_plots(paths.config / "plots.yaml")
    mk = local_markets(load_markets(paths.config / "markets.yaml"))
    p = opts.params()
    res = SIM.optimise(data.df, cfg, plots, mk, p, forecast=load_forecast_source(paths, p.price_method))
    files = SIM.save_result(res, paths.reports, data.is_synthetic)
    png = SIM.plot_calendar(res, p, paths.reports / "calendar.png",
                            "SYNTHETIC DATA" if data.is_synthetic else "")
    return {"plantings": len(res.assignments), "metrics": res.metrics, "result": res, "params": p,
            "files": [str(files["csv"]), str(files["json"]), str(png)]}


def step_report(paths: Paths, data=None) -> dict:
    from farm.analysis.report import build_report
    data = data or load_prices(paths)
    path = build_report(paths, data, load_crops(paths.config / "crops.yaml"),
                        load_markets(paths.config / "markets.yaml"),
                        paths.reports / "plan.csv", paths.reports / "plan_summary.json")
    return {"files": [str(path)]}


def step_ingest(paths: Paths, opts: RefreshOptions, log: Log,
                confirm: Callable[[dict], bool] | None = None, client=None,
                stop: threading.Event | None = None) -> dict:
    """Incremental CEDA ingest for a profile. ``confirm(plan_summary)`` is asked before a
    ``full`` profile starts; returning False skips the step. Setting ``stop`` (another
    thread, e.g. the web UI's Cancel) interrupts the fetch cleanly."""
    from farm.ingest import ceda as C
    today = date.today()
    end = opts.ingest_end or today
    cc = C.load_ceda_config(paths.config / "ceda_ids.yaml")
    policy = C.CachePolicy(recent_days=opts.recent_days if opts.recent_days is not None
                           else C.REFRESH_RECENT_DAYS, max_age_hours=20.0, force=opts.full_refetch)
    full_plan = C.plan_profile(cc, paths, "full", opts.ingest_start, end)
    scope_keys = {s for s in C.plan_profile(cc, paths, opts.profile, opts.ingest_start, end)}
    rate = C.rate_from_args(opts.rate, opts.sleep_s)
    kw = dict(specs=full_plan, fetch_scope=lambda s: s in scope_keys, policy=policy,
              rate=rate, workers=opts.workers, today=today)
    plan = C.run_ingest(paths, opts.ingest_start, end, dry_run=True, progress=lambda m: None, **kw)
    n = plan["requests_not_cached"]
    log(f"profile {opts.profile}: {plan['requests']:,} requests in scope, {n:,} to fetch "
        f"(ETA ~{plan['estimated_minutes']} min with {opts.workers} workers at <= {rate:g} req/s; "
        f"serial ~{plan['estimated_minutes_serial']} min)"
        + (" [--full: ignoring cache]" if opts.full_refetch else ""))
    log("  " + ", ".join(f"{k}: {v:,}" for k, v in sorted(plan["by_endpoint"].items())))
    if n and opts.profile == "full" and confirm is not None and not confirm(plan):
        return {"status": "skipped", "reason": "not confirmed", "plan": plan}
    if n and client is None:
        C.preflight(cc.base_url)
    try:
        summary = C.run_ingest(paths, opts.ingest_start, end, client=client, progress=None,
                               show_progress=opts.show_progress, stop=stop, **kw)
    except KeyboardInterrupt:
        if stop is not None and stop.is_set():
            raise RuntimeError("cancelled by user; every finished request is cached - "
                               "re-run to resume") from None
        raise
    stats = summary.get("stats", {})
    log(f"fetched {stats.get('fetched', 0):,}, cached {stats.get('cached', 0):,}, "
        f"failed {stats.get('failed', 0):,}, rows {stats.get('rows', 0):,}")
    return {"status": "ok", "plan": {k: plan[k] for k in ("requests", "requests_not_cached",
                                                          "estimated_minutes", "estimated_minutes_serial",
                                                          "workers", "rate_per_s")},
            "fetch_seconds": summary.get("seconds"),
            "stats": {k: v for k, v in stats.items() if k != "capped_chunks"},
            "capped_chunks": len(stats.get("capped_chunks", [])),
            "rows_daily": sum(summary.get("rows", {}).values()),
            "rows_monthly": sum(summary.get("rows_monthly", {}).values())}


def step_weather(paths: Paths, opts: RefreshOptions, log: Log, client=None) -> dict:
    """Incremental Open-Meteo archive ingest (both profiles; ~7 points x 5 chunks).
    Closed decade chunks are reused; the current-year chunk is fetched again when its
    cache is older than 20 h. ``--full`` refetches everything."""
    from farm.ingest import weather as W
    plan = W.plan(paths, force=opts.full_refetch)
    n = sum(r["fetch"] for r in plan)
    log(f"weather: {len(plan)} Open-Meteo archive chunks, {n} to fetch")
    if n and client is None:
        W.preflight()
    s = W.run_weather_ingest(paths, client=client, force=opts.full_refetch, log_fn=log)
    return {"status": "ok" if not s["failed"] else "partial", **{k: s[k] for k in
            ("requests", "requests_to_fetch", "fetched", "cached", "failed")},
            "points": {k: v["last"] for k, v in s["points"].items()}}


# --------------------------------------------------------------------------
# Data status
# --------------------------------------------------------------------------


def data_status(paths: Paths) -> dict:
    """What is in data/karur.duckdb: source (synthetic/real), rows, date range."""
    out: dict = {"db_exists": paths.duckdb.exists(), "data_source": "none", "sources": {},
                 "rows": 0, "rows_monthly": 0, "earliest_date": None, "latest_date": None,
                 "latest_monthly": None, "built_at": None}
    if not paths.duckdb.exists():
        return out
    con = duckdb.connect(str(paths.duckdb), read_only=True)
    try:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        n, lo, hi = con.execute("SELECT count(*), min(date), max(date) FROM prices").fetchone()
        out.update(rows=int(n), earliest_date=str(lo) if lo else None, latest_date=str(hi) if hi else None)
        out["sources"] = {k: int(v) for k, v in
                          con.execute("SELECT source, count(*) FROM prices GROUP BY 1 ORDER BY 1").fetchall()}
        if "prices_monthly" in tables:
            m, mhi = con.execute("SELECT count(*), max(month) FROM prices_monthly").fetchone()
            out.update(rows_monthly=int(m), latest_monthly=str(mhi) if mhi else None)
        if "meta" in tables:
            out["built_at"] = con.execute("SELECT built_at FROM meta").fetchone()[0]
    finally:
        con.close()
    srcs = set(out["sources"])
    out["data_source"] = ("synthetic" if srcs == {SYNTHETIC_SOURCE}
                          else "mixed" if SYNTHETIC_SOURCE in srcs else "real" if srcs else "none")
    return out


def status_path(paths: Paths) -> Path:
    return paths.reports / STATUS_FILE


def read_status(paths: Paths) -> dict | None:
    p = status_path(paths)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


def _jsonable(d: dict) -> dict:
    """Drop the heavy in-memory objects the step functions return for the CLI/UI."""
    out = {k: v for k, v in d.items() if k not in ("result", "table", "summary", "params")}
    if isinstance(out.get("metrics"), dict):    # keep the status file small
        out["metrics"] = {k: v for k, v in out["metrics"].items() if k != "forecast_usage"}
    return out


def run_refresh(paths: Paths, opts: RefreshOptions, log: Log = print,
                confirm: Callable[[dict], bool] | None = None, client=None,
                weather_client=None, stop: threading.Event | None = None) -> dict:
    """Run every step, write reports/refresh_status.json and return it.

    A failed ingest (e.g. no network) is recorded as a warning and the model is rebuilt
    from the data already on disk; a failure in any later step stops the run.
    ``stop`` (optional): when set from another thread, the CEDA fetch is interrupted and
    the run stops before the next step (the status file records "cancelled by user").
    """
    t0 = time.monotonic()
    status: dict = {"started_at": _now(), "finished_at": None, "seconds": None, "ok": False,
                    "options": json.loads(json.dumps(asdict(opts), default=str)),
                    "steps": [], "warnings": []}
    warn = status["warnings"]
    data = None

    def banner(i: int, name: str) -> None:
        log(f"==== [{i}/{len(STEPS)}] {name} ====")

    def run(i: int, name: str, fn: Callable[[], dict], fatal: bool = True) -> dict | None:
        if stop is not None and stop.is_set():
            raise _Stop("cancelled by user")
        banner(i, name)
        rec = {"step": name, "status": "running", "started_at": _now()}
        s0 = time.monotonic()
        try:
            out = fn() or {}
            rec["status"] = out.pop("status", "ok") if isinstance(out, dict) else "ok"
            rec["details"] = _jsonable(out)
        except Exception as exc:  # noqa: BLE001 - recorded in the status file
            rec["status"] = "error"
            rec["error"] = f"{type(exc).__name__}: {exc}"
            rec["traceback"] = traceback.format_exc(limit=4)
            out = None
        rec["finished_at"] = _now()
        rec["seconds"] = round(time.monotonic() - s0, 2)
        status["steps"].append(rec)
        log(f"     {name}: {rec['status']} in {rec['seconds']:.1f}s"
            + (f" - {rec['error']}" if rec.get("error") else ""))
        if rec["status"] == "error" and fatal:
            raise _Stop(rec["error"])
        return out

    try:
        if opts.skip_ingest:
            banner(1, "ingest")
            status["steps"].append({"step": "ingest", "status": "skipped", "reason": "--skip-ingest",
                                    "started_at": _now(), "finished_at": _now(), "seconds": 0.0})
            log("     ingest: skipped (--skip-ingest)")
        else:
            r = run(1, "ingest", lambda: step_ingest(paths, opts, log, confirm, client, stop), fatal=False)
            rec = status["steps"][-1]
            if rec["status"] == "error":
                warn.append(f"ingest failed ({rec['error']}); modelled the data already on disk")
            elif rec["status"] == "skipped":
                warn.append(f"ingest skipped ({rec.get('details', {}).get('reason', '')})")
            elif r:
                st = r.get("stats", {})
                if st.get("failed"):
                    warn.append(f"ingest: {st['failed']} request(s) failed; re-run `farm refresh` to retry")
                if r.get("capped_chunks"):
                    warn.append(f"ingest: {r['capped_chunks']} chunk(s) hit the 500-row cap and were split")
            if opts.weather and not (stop is not None and stop.is_set()):
                try:
                    wr = step_weather(paths, opts, log, weather_client)
                except Exception as exc:  # noqa: BLE001 - weather is optional
                    wr = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
                status["weather_ingest"] = wr
                log(f"     weather: {wr['status']}" + (f" - {wr['error']}" if wr.get("error") else ""))
                if wr["status"] == "error":
                    warn.append(f"weather ingest failed ({wr['error']}); weather features use the data on disk")
                elif wr.get("failed"):
                    warn.append(f"weather ingest: {wr['failed']} chunk(s) failed; re-run to retry")
        run(2, "build-db", lambda: step_build_db(paths, opts.include_synthetic))
        data = load_prices(paths)
        run(3, "seasonality", lambda: step_seasonality(paths, data))
        if opts.skip_backtest:
            banner(4, "backtest")
            from farm.forecast.predict import load_selection
            prev = load_selection(paths.reports)
            reason = "--skip-backtest" + ("; reusing reports/forecast_selection.json from "
                                          f"{prev.get('generated_at')}" if prev else
                                          "; no previous selection, forecasts use climatology")
            status["steps"].append({"step": "backtest", "status": "skipped", "reason": reason,
                                    "started_at": _now(), "finished_at": _now(), "seconds": 0.0})
            log(f"     backtest: skipped ({reason})")
        else:
            run(4, "backtest", lambda: step_backtest(paths, data, log=log))
        fc = run(5, "forecast", lambda: step_forecast(paths, data), fatal=False)
        rec = status["steps"][-1]
        if rec["status"] == "error":
            warn.append(f"forecast failed ({rec['error']}); harvest-dist/simulate fell back to empirical")
            (paths.reports / "forecast_latest.parquet").unlink(missing_ok=True)
        elif fc:
            warn.append(fc["staleness"])
        hd = run(6, "harvest-dist", lambda: step_harvest_dist(
            paths, data, opts.sim.include_multi_year, method=opts.sim.price_method,
            start=opts.sim.start))
        sim = run(7, "simulate", lambda: step_simulate(paths, opts.sim, data))
        if sim and not sim["metrics"].get("meets_min_p10", True):
            warn.append(f"simulate: no plan met --min-p10 {opts.sim.min_p10:,.0f}; kept the best p10")
        status["price_method"] = opts.sim.price_method
        status["forecast"] = {
            "origin": fc.get("origin") if fc else None, "lag_months": fc.get("lag_months") if fc else None,
            "crop_status": fc.get("crop_status") if fc else None,
            "models_used_from_origin": fc.get("models_used") if fc else {},
            "harvest_dist_rows_using_forecast": hd.get("rows_using_forecast") if hd else None,
            "simulate_options_using_forecast": (sim["metrics"]["forecast_usage"]["options_using_forecast"]
                                                if sim else None),
            "simulate_forecast_usage_by_crop": (sim["metrics"]["forecast_usage"]["by_crop"] if sim else {}),
        }
        run(8, "report", lambda: step_report(paths, data))
        status["ok"] = True
    except _Stop as exc:
        warn.append(f"stopped: {exc}")

    ds = data_status(paths)
    status["data"] = ds
    status["data_source"] = ds["data_source"]
    status["latest_data_date"] = ds["latest_date"]
    status["row_counts"] = {"prices": ds["rows"], "prices_monthly": ds["rows_monthly"],
                            **{f"source:{k}": v for k, v in ds["sources"].items()}}
    if ds["data_source"] in ("synthetic", "mixed"):
        warn.insert(0, "SYNTHETIC DATA: the model ran on `farm dev-synth` prices, not real mandi prices")
    if ds["latest_date"] and ds["data_source"] != "synthetic":
        age = (date.today() - date.fromisoformat(ds["latest_date"][:10])).days
        if age > STALE_DAYS:
            warn.append(f"latest price is {ds['latest_date']} ({age} days old); CEDA lags ~13 months - "
                        "fill recent months with `farm ingest --from-csv`")
    status["finished_at"] = _now()
    status["seconds"] = round(time.monotonic() - t0, 2)
    paths.reports.mkdir(parents=True, exist_ok=True)
    status_path(paths).write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
    log(f"==== done in {status['seconds']:.1f}s: {'OK' if status['ok'] else 'FAILED'}; "
        f"wrote {status_path(paths)} ====")
    for w in warn:
        log(f"WARNING: {w}")
    return status


class _Stop(Exception):
    pass


def plan_start_from_summary(paths: Paths) -> date | None:
    """Horizon start of the saved plan (reports/plan_summary.json), if any."""
    p = paths.reports / "plan_summary.json"
    if not p.exists():
        return None
    try:
        return date.fromisoformat(json.loads(p.read_text())["params"]["start"][:10])
    except (KeyError, ValueError, json.JSONDecodeError):
        return None


__all__ = ["RefreshOptions", "SimOptions", "run_refresh", "read_status", "data_status",
           "step_build_db", "step_seasonality", "step_harvest_dist", "step_simulate", "step_report",
           "step_backtest", "step_forecast", "load_forecast_source",
           "step_ingest", "STEPS", "default_plan_start", "plan_start_from_summary"]
