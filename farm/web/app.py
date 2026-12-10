"""FastAPI app for the local web UI (``farm serve``).

* ``/api/...``  JSON endpoints (see the route list below) that call the pipeline directly.
* ``/``         the built React app from ``farm/web/static/`` (single-page app: unknown
  paths fall back to ``index.html``).

Create it with :func:`create_app` (tests pass a throwaway project root).
"""

from __future__ import annotations

import asyncio
import io
import json
from datetime import date
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse

from farm.config import Paths, get_paths
from farm.web import services as S
from farm.web.jobs import Busy, JobManager

STATIC = Path(__file__).resolve().parent / "static"


def J(obj: Any, status_code: int = 200) -> JSONResponse:
    return JSONResponse(S.clean(obj), status_code=status_code)


def _csv_list(v: Optional[str]) -> list[str]:
    return [x for x in (v or "").split(",") if x.strip()]


def create_app(paths: Paths | None = None, static_dir: Path | None = None) -> FastAPI:
    paths = paths or get_paths()
    static_dir = static_dir or STATIC
    store = S.Store(paths)
    jobs = JobManager(log_dir=paths.reports / "jobs")
    from farm.web.commands import register_all
    register_all(jobs, paths, store)

    app = FastAPI(title="Karur farm", version="0.1.0", docs_url="/api/docs-ui", openapi_url="/api/openapi.json")
    app.state.paths, app.state.store, app.state.jobs = paths, store, jobs
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(FileNotFoundError)
    async def _fnf(_: Request, exc: FileNotFoundError):
        return J({"detail": str(exc), "hint": "no data yet - generate synthetic data or run an ingest"}, 404)

    # ------------------------------------------------------------------ meta / status
    @app.get("/api/meta")
    def meta():
        return J({"root": str(paths.root), "today": S.today_ist(), "commands": {
            k: d for k, (_, d) in jobs.commands.items()}, "static_built": (static_dir / "index.html").exists()})

    @app.get("/api/status")
    def status():
        return J(S.status(paths, store))

    @app.get("/api/coverage")
    def coverage():
        return J(S.coverage(paths, store))

    @app.get("/api/ingest/plan")
    def ingest_plan(profile: str = "quick", workers: int = 4, rate: Optional[float] = None,
                    full_refetch: bool = False):
        if profile not in ("quick", "full"):
            raise HTTPException(400, "profile must be quick or full")
        if not 1 <= workers <= 16:
            raise HTTPException(400, "workers must be 1-16")
        if rate is not None and not 0 < rate <= 20:
            raise HTTPException(400, "rate must be in (0, 20] requests/second")
        return J(S.ingest_plan(paths, profile, workers, rate, full_refetch))

    # ------------------------------------------------------------------ crops / config
    @app.get("/api/crops")
    def crops():
        return J(S.crops(paths, store))

    @app.get("/api/crops/{key}")
    def crop(key: str):
        try:
            return J(S.crop_detail(paths, store, key))
        except KeyError:
            raise HTTPException(404, f"unknown crop {key!r}") from None

    @app.put("/api/crops/{key}")
    def crop_put(key: str, body: dict = Body(...)):
        from farm.web.yaml_edit import EditError
        try:
            changes = S.edit_crop(paths, key, body.get("edits") or [], body.get("note", ""))
        except KeyError:
            raise HTTPException(404, f"unknown crop {key!r}") from None
        except EditError as exc:
            raise HTTPException(422, str(exc)) from None
        return J({"changes": changes, "crop": S.crop_detail(paths, store, key)})

    @app.get("/api/config")
    def config_get():
        return J(S.get_settings(paths))

    @app.put("/api/config/forecast")
    def config_forecast(body: dict = Body(...)):
        from farm.web.yaml_edit import EditError
        try:
            return J({"forecast": S.put_forecast_settings(paths, body)})
        except EditError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.put("/api/config/defaults")
    def config_defaults(body: dict = Body(...)):
        from farm.web.yaml_edit import EditError
        try:
            ch = S.put_defaults(paths, body.get("values") or {}, body.get("note", ""))
        except EditError as exc:
            raise HTTPException(422, str(exc)) from None
        return J({"changes": ch, "settings": S.get_settings(paths)})

    # ------------------------------------------------------------------ analysis
    @app.get("/api/prices")
    def prices(crops: str = "small_onion", districts: Optional[str] = None, freq: str = "monthly",
               start: Optional[str] = None, end: Optional[str] = None):
        if freq not in ("daily", "monthly", "long"):
            raise HTTPException(400, "freq must be daily, monthly or long")
        return J(S.prices(paths, store, _csv_list(crops), _csv_list(districts) or None, freq, start, end))

    @app.get("/api/seasonality")
    def seasonality(commodities: Optional[str] = None):
        return J(S.seasonality(paths, store, _csv_list(commodities) or None))

    @app.get("/api/harvest")
    def harvest(crop: str, plant: Optional[str] = None, irrigation: str = "flood", method: str = "blend",
                yield_units: Optional[float] = Query(None, alias="yield"), cost: Optional[float] = None):
        if irrigation not in ("flood", "drip"):
            raise HTTPException(400, "irrigation must be flood or drip")
        if method not in ("empirical", "forecast", "blend"):
            raise HTTPException(400, "method must be empirical, forecast or blend")
        cfg = store.crops()
        if crop not in cfg.crops:
            raise HTTPException(404, f"unknown crop {crop!r}")
        if plant:
            d = date.fromisoformat(plant[:10])
        else:
            t = S.today_ist()
            m = min(cfg.crops[crop].planting_months)
            d = date(t.year + (m <= t.month), m, 1)
        return J(S.harvest(paths, store, crop, d, irrigation, method, yield_units, cost))

    @app.get("/api/recommend")
    async def recommend(months: int = 3, max_ploss: Optional[float] = 0.3, irrigation: str = "flood",
                        method: str = "blend", top: int = 5):
        from farm.web import recommend as R
        if not 1 <= months <= 6:
            raise HTTPException(400, "months must be 1-6")
        if max_ploss is not None and not 0 <= max_ploss <= 1:
            raise HTTPException(400, "max_ploss must be between 0 and 1 (omit it for no filter)")
        if irrigation not in ("flood", "drip"):
            raise HTTPException(400, "irrigation must be flood or drip")
        if method not in ("empirical", "forecast", "blend"):
            raise HTTPException(400, "method must be empirical, forecast or blend")
        if not 1 <= top <= 10:
            raise HTTPException(400, "top must be 1-10")
        out = await asyncio.to_thread(R.recommend, paths, store, months, irrigation, method, max_ploss, top)
        return J(out)

    @app.get("/api/attention")
    def attention():
        from farm.web import recommend as R
        return J(R.attention(paths, store, jobs))

    @app.get("/api/forecast")
    def forecast(crop: Optional[str] = None, scope: Optional[str] = None):
        return J(S.forecast(paths, store, crop, scope))

    @app.get("/api/plan")
    def plan():
        return J(S.plan(paths, store))

    @app.get("/api/plan/runs")
    def plan_runs():
        return J({"runs": S.list_runs(paths)})

    @app.get("/api/plan/runs/{rid}")
    def plan_run(rid: str):
        try:
            return J(S.run_payload(paths, rid))
        except KeyError:
            raise HTTPException(404, "unknown run") from None

    @app.post("/api/plan/runs/{rid}/promote")
    def plan_promote(rid: str):
        try:
            S.promote_run(paths, rid)
        except KeyError:
            raise HTTPException(404, "unknown run") from None
        return J({"ok": True})

    @app.get("/api/plan/compare")
    def plan_compare():
        return J(S.compare_runs(paths))

    @app.post("/api/plan/score")
    async def plan_score(file: UploadFile = File(...), method: str = Form("empirical")):
        raw = await file.read()
        try:
            cal = pd.read_csv(io.BytesIO(raw))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, f"could not read the CSV: {exc}") from None
        out = await asyncio.to_thread(S.score_calendar, paths, store, cal, method)
        return J(out, 422 if out.get("errors") else 200)

    @app.get("/api/plan/download")
    def plan_download(kind: str = "plan", run: Optional[str] = None):
        from farm.ui import helpers as U
        if run:
            d = S.runs_dir(paths) / run
            if not (d / "plan.csv").exists() or ".." in run:
                raise HTTPException(404, "unknown run")
            p = pd.read_csv(d / "plan.csv", parse_dates=["plant", "harvest_from", "harvest_to"])
        else:
            p, _ = U.load_plan(paths)
        if p.empty:
            raise HTTPException(404, "no plan yet")
        body = U.calendar_csv_bytes(p) if kind == "calendar" else U.plan_csv_bytes(p)
        name = "calendar.csv" if kind == "calendar" else "plan.csv"
        return Response(body, media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/plots")
    def plots():
        return J(S.plots(paths, store))

    @app.put("/api/plots")
    def plots_put(body: dict = Body(...)):
        try:
            return J(S.save_plots(paths, body.get("plots") or []))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/weather")
    def weather():
        return J(S.weather(paths, store))

    @app.get("/api/docs")
    def docs():
        return J({"docs": S.docs_list(paths)})

    @app.get("/api/docs/{name}")
    def doc(name: str):
        try:
            return PlainTextResponse(S.doc_text(paths, name), media_type="text/markdown; charset=utf-8")
        except KeyError:
            raise HTTPException(404, "unknown doc") from None

    @app.get("/api/reports/{name}")
    def report_file(name: str):
        allowed = {"calendar.png", "seasonality.png", "latest.md", "forecast_backtest.md", "forecast_latest.md"}
        p = paths.reports / name
        if name not in allowed or not p.exists():
            raise HTTPException(404, "not found")
        return FileResponse(p)

    # ------------------------------------------------------------------ uploads
    @app.get("/api/uploads")
    def uploads():
        return J({"uploads": S.uploads(paths)})

    @app.post("/api/upload-csv")
    async def upload_csv(file: UploadFile = File(...), state: str = Form("TN"), format: str = Form("auto"),
                         arrivals_unit: str = Form("tonnes"), rebuild: bool = Form(True)):
        if format not in ("auto", "agmarknet", "ceda"):
            raise HTTPException(400, "format must be auto, agmarknet or ceda")
        if arrivals_unit not in ("tonnes", "quintals"):
            raise HTTPException(400, "arrivals_unit must be tonnes or quintals")
        raw = await file.read()
        if not raw:
            raise HTTPException(422, "empty file")
        try:
            out = await asyncio.to_thread(S.import_upload, paths, store, file.filename or "upload.csv", raw,
                                          state, format, arrivals_unit)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            raise HTTPException(422, f"import failed: {type(exc).__name__}: {exc}") from None
        out["build_job"] = None
        if rebuild:
            try:
                out["build_job"] = jobs.start("build-db", {"include_synthetic": "auto"}).id
            except Busy as b:
                out["build_busy"] = b.job.id
        return J(out)

    # ------------------------------------------------------------------ jobs
    @app.get("/api/jobs")
    def jobs_list():
        return J({"jobs": [j.summary(with_result=False) for j in jobs.list()],
                  "running": jobs.running.id if jobs.running else None,
                  "commands": {k: d for k, (_, d) in jobs.commands.items()}})

    @app.post("/api/jobs")
    def jobs_start(body: dict = Body(...)):
        cmd = body.get("command")
        if cmd not in jobs.commands:
            raise HTTPException(400, f"unknown command {cmd!r}; one of {sorted(jobs.commands)}")
        args = body.get("args") or {}
        if cmd in ("simulate", "refresh"):
            from farm.web.commands import sim_options
            try:
                sim_options(args.get("sim") or args)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
        try:
            job = jobs.start(cmd, args)
        except Busy as b:
            return J({"detail": f"another job is running: {b.job.command} ({b.job.id})",
                      "running_job": b.job.id, "running_command": b.job.command}, 409)
        return J(job.summary(), 202)

    @app.get("/api/jobs/{jid}")
    def job_get(jid: str, tail: int = 200):
        j = jobs.get(jid)
        if j is None:
            raise HTTPException(404, "unknown job")
        d = j.summary()
        d["lines"] = j.lines[-tail:] if tail > 0 else []
        return J(d)

    @app.post("/api/jobs/{jid}/cancel")
    def job_cancel(jid: str):
        j = jobs.cancel(jid)
        if j is None:
            raise HTTPException(404, "unknown job")
        return J(j.summary(with_result=False))

    @app.get("/api/jobs/{jid}/logs")
    async def job_logs(jid: str, request: Request, since: int = 0):
        j = jobs.get(jid)
        if j is None:
            raise HTTPException(404, "unknown job")

        async def gen():
            i = max(0, since)
            while True:
                lines = j.lines
                while i < len(lines):
                    yield f"event: line\ndata: {json.dumps({'i': i, 'line': lines[i]})}\n\n"
                    i += 1
                if j.status not in ("queued", "running"):
                    yield f"event: done\ndata: {json.dumps(S.clean(j.summary()))}\n\n"
                    return
                if await request.is_disconnected():
                    return
                await asyncio.to_thread(jobs.wait_lines, j, i, 1.0)
                yield ": keep-alive\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------------ SPA
    @app.get("/api/{rest:path}")
    def api_404(rest: str):
        raise HTTPException(404, f"no API route /api/{rest}")

    @app.get("/{rest:path}")
    def spa(rest: str):
        if not (static_dir / "index.html").exists():
            return PlainTextResponse("The web UI is not built: run `make web-build` (needs Node) - the API "
                                     "is up at /api/status.", status_code=503)
        f = (static_dir / rest).resolve()
        if rest and f.is_file() and static_dir.resolve() in f.parents:
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if rest.startswith("assets/") else {}
            return FileResponse(f, headers=headers)
        return FileResponse(static_dir / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def serve(host: str = "127.0.0.1", port: int = 8787, open_browser: bool = True) -> None:
    import threading
    import webbrowser

    import uvicorn
    app = create_app()
    url = f"http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}/"
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"Karur farm web UI: {url}  (API: {url}api/status; Ctrl-C to stop)")
    uvicorn.run(app, host=host, port=port, log_level="warning")
