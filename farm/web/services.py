"""Data functions behind the web API. They call the same pipeline / analysis / UI helper
functions the CLI and the Streamlit app use; nothing here re-implements a model.

Every function returns plain Python (dicts, lists, numbers, ISO date strings) so
:func:`clean` can turn it into JSON.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import threading
import time
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from farm.config import SOILS, Paths, load_crops, load_forecast_settings, load_plots, load_yaml

IST = timezone(timedelta(hours=5, minutes=30))
CROP_LOG = "crops_changes.jsonl"
PLAN_RUNS = "plan_runs"


def today_ist() -> date:
    return datetime.now(IST).date()


# --------------------------------------------------------------------------
# JSON
# --------------------------------------------------------------------------


def clean(obj: Any) -> Any:
    """Recursively convert numpy/pandas/dates/paths to JSON-safe Python; NaN/inf -> None."""
    if obj is None or isinstance(obj, (str, bool)):
        return obj
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        return f if math.isfinite(f) else None
    if isinstance(obj, pd.Timestamp):
        if pd.isna(obj):
            return None
        return obj.strftime("%Y-%m-%d") if (obj.hour, obj.minute, obj.second) == (0, 0, 0) else obj.isoformat()
    if isinstance(obj, datetime):
        return obj.isoformat(timespec="seconds")
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, pd.DataFrame):
        return records(obj)
    if isinstance(obj, pd.Series):
        return clean(obj.tolist())
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, np.ndarray)):
        return [clean(v) for v in (obj.tolist() if isinstance(obj, np.ndarray) else obj)]
    if obj is pd.NaT:
        return None
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    return str(obj)


def records(df: pd.DataFrame | None) -> list[dict]:
    """DataFrame -> list of row dicts (dates as YYYY-MM-DD, NaN -> None)."""
    if df is None or len(df) == 0:
        return []
    d = df.copy()
    for c in d.columns:
        if pd.api.types.is_datetime64_any_dtype(d[c]):
            s = d[c]
            has_time = ((s.dt.hour != 0) | (s.dt.minute != 0)).fillna(False).any()
            d[c] = s.dt.strftime("%Y-%m-%dT%H:%M:%S" if has_time else "%Y-%m-%d").where(s.notna(), None)
    return [clean(r) for r in d.to_dict(orient="records")]


# --------------------------------------------------------------------------
# Cached loads (keyed on file mtimes)
# --------------------------------------------------------------------------


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


class Store:
    """Per-app cache of the expensive loads (prices DataFrame, monthly panels, configs)."""

    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[Any, Any]] = {}
        self._wx_fail: dict[str, float] = {}

    def _get(self, key: str, stamp: Any, fn):
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None and hit[0] == stamp:
                return hit[1]
        val = fn()
        with self._lock:
            self._cache[key] = (stamp, val)
        return val

    def prices(self):
        """PriceData or None when there is no database yet."""
        from farm.db import load_prices
        p = self.paths.duckdb
        if not p.exists():
            return None
        return self._get("prices", _mtime(p), lambda: load_prices(self.paths))

    def crops(self):
        p = self.paths.config / "crops.yaml"
        return self._get("crops", _mtime(p), lambda: load_crops(p, self.paths.manual))

    def plots(self):
        p = self.paths.config / "plots.yaml"
        return self._get("plots", _mtime(p), lambda: load_plots(p))

    def markets(self):
        from farm.analysis.common import local_markets
        from farm.config import load_markets
        p = self.paths.config / "markets.yaml"
        return self._get("markets", _mtime(p), lambda: local_markets(load_markets(p)))

    def monthly_long(self):
        from farm.ui.helpers import load_monthly_long
        return self._get("monthly_long", _mtime(self.paths.duckdb), lambda: load_monthly_long(self.paths))

    def season_index(self) -> pd.DataFrame:
        p = self.paths.reports / "seasonality_index.csv"
        return self._get("season_idx", _mtime(p), lambda: pd.read_csv(p) if p.exists() else pd.DataFrame())

    def panel(self, commodity: str):
        from farm.forecast.series import build_panel
        data = self.prices()
        return self._get(f"panel:{commodity}", _mtime(self.paths.duckdb),
                         lambda: build_panel(self.paths, data, [commodity])[0])

    def weather_history(self):
        from farm.ingest import weather as W
        stamp = (_mtime(W.weather_dir(self.paths) / "monthly.parquet"),
                 _mtime(W.weather_dir(self.paths, True) / "monthly.parquet"))

        def load():
            monthly, src = W.load_monthly(self.paths)
            wc = W.load_weather_config(self.paths.config / "weather_points.yaml")
            daily, _ = W.load_daily(self.paths, wc.fallback)
            return monthly, daily, src, wc.fallback
        return self._get("wx_hist", stamp, load)

    def weather_forecast(self, lat: float, lon: float):
        """Open-Meteo 16-day forecast (cached 3 h on disk by fetch_forecast); after a failed
        fetch, do not retry the network for 10 minutes."""
        from farm.ingest import weather as W
        key = f"{lat:.4f},{lon:.4f}"
        if time.time() - self._wx_fail.get(key, 0) < 600:
            # serve the cache only: a 0-hour window makes it 'stale' but never fetches
            cp = self.paths.raw / "weather" / f"forecast_{lat:.4f}_{lon:.4f}.json"
            if cp.exists():
                fc, meta = W.fetch_forecast(self.paths, lat, lon, max_age_hours=1e9)
                meta["stale"] = True
                meta["error"] = meta.get("error") or "network retry suppressed for 10 min after a failure"
                return fc, meta
            return pd.DataFrame(), {"error": "Open-Meteo unreachable (retrying in 10 min); nothing cached",
                                    "fetched_at": None, "stale": False, "from_cache": False}
        fc, meta = W.fetch_forecast(self.paths, lat, lon, max_age_hours=3.0)
        if meta.get("error"):
            self._wx_fail[key] = time.time()
        return fc, meta


# --------------------------------------------------------------------------
# Status / coverage
# --------------------------------------------------------------------------


def dir_size(p: Path) -> tuple[int, int]:
    """(bytes, files) under ``p``."""
    if not p.exists():
        return 0, 0
    if p.is_file():
        return p.stat().st_size, 1
    total = n = 0
    for root, _, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
                n += 1
            except OSError:
                pass
    return total, n


def cache_sizes(paths: Paths) -> list[dict]:
    items = [
        ("raw CEDA JSON cache", paths.raw / "ceda", "one JSON file per CEDA request; makes re-runs free"),
        ("raw weather cache", paths.raw / "weather", "Open-Meteo archive chunks + the 16-day forecast"),
        ("uploaded CSVs", paths.raw / "agmarknet" / "uploads", "Agmarknet 2.0 exports uploaded here"),
        ("CEDA daily Parquet", paths.parquet / "ceda", "normalised daily district prices"),
        ("CSV-import Parquet", paths.parquet / "csv_import", "normalised rows from uploaded exports"),
        ("synthetic Parquet", paths.parquet / "synthetic", "fake dev data (farm dev-synth)"),
        ("weather Parquet", paths.parquet / "weather", "daily + monthly weather per point"),
        ("monthly long history", paths.parquet_long, "state-level monthly prices back to 2006"),
        ("DuckDB database", paths.duckdb, "data/karur.duckdb - rebuilt by build-db"),
        ("reports", paths.reports, "plans, forecasts, backtests, charts"),
    ]
    out = []
    for label, p, what in items:
        b, n = dir_size(p)
        out.append({"label": label, "path": str(p.relative_to(paths.root)) if p.is_relative_to(paths.root)
                    else str(p), "bytes": b, "files": n, "what": what})
    return out


def _source_dirs(paths: Paths) -> dict[str, int]:
    from farm.db import parquet_sources
    return {k: len(v) for k, v in parquet_sources(paths).items()}


def status(paths: Paths, store: Store) -> dict:
    from farm.pipeline import data_status, read_status
    from farm.ui import helpers as U
    ds = data_status(paths)
    st = read_status(paths)
    today = today_ist()
    latest = ds.get("latest_date")
    gap = (today - date.fromisoformat(latest[:10])).days if latest else None
    level, text = U.data_banner(ds)
    plan_sum = {}
    pj = paths.reports / "plan_summary.json"
    if pj.exists():
        try:
            plan_sum = json.loads(pj.read_text())
        except ValueError:
            plan_sum = {}
    season = None
    try:
        monthly, daily, wsrc, pt = store.weather_history()
        s = U.season_anomaly(daily, monthly, pt)
        season = {"line": U.season_line(s, wsrc), "source": wsrc, **(s or {})} if s else \
            {"line": U.season_line(None, wsrc), "source": wsrc}
    except Exception as exc:  # noqa: BLE001
        season = {"line": f"weather history unavailable: {exc}", "source": "none"}
    li = paths.raw / "ceda" / "last_ingest.json"
    last_ingest = None
    if li.exists():
        try:
            last_ingest = json.loads(li.read_text())
            last_ingest = {k: last_ingest.get(k) for k in ("requests", "requests_not_cached", "seconds",
                                                           "interrupted", "stats", "workers", "rate_per_s")}
        except ValueError:
            last_ingest = None
    srcdirs = _source_dirs(paths)
    checklist = [
        {"key": "install", "label": "Install and start the app", "done": True,
         "detail": "You are running it (`farm serve`)."},
        {"key": "data", "label": "Get some data into the database", "done": ds["db_exists"],
         "detail": "Real: run a quick ingest. Offline: generate synthetic data (`farm dev-synth`) and rebuild.",
         "action": None if ds["db_exists"] else {"command": "dev-synth", "label": "Generate synthetic data"}},
        {"key": "ingest", "label": "Quick CEDA ingest (real prices, ~4,000 requests the first time)",
         "done": "ceda" in srcdirs,
         "detail": "Pulls daily prices for 5 core districts from the CEDA mirror; needs network access to "
                   "agmarknet.ceda.ashoka.edu.in.",
         "action": None if "ceda" in srcdirs else {"command": "ingest", "args": {"source": "ceda", "profile": "quick"},
                                                   "label": "Run quick ingest", "confirm": "ingest-quick"}},
        {"key": "upload", "label": "Upload recent Agmarknet CSVs (fills CEDA's ~13-month lag)",
         "done": "csv_import" in srcdirs, "detail": "Data page: export from Agmarknet 2.0 by hand, then upload.",
         "link": "/data#upload"},
        {"key": "backtest", "label": "Backtest the forecast models",
         "done": (paths.reports / "forecast_selection.json").exists(),
         "detail": "Measures which model is trustworthy at which horizon (about a minute).",
         "action": {"command": "backtest", "label": "Run backtest"}},
        {"key": "plan", "label": "Optimise a planting plan", "done": (paths.reports / "plan.csv").exists(),
         "detail": "Assigns crops to plots over the next 12 months and simulates the margin.",
         "action": {"command": "simulate", "label": "Run optimiser"}},
    ]
    return {
        "today": today.isoformat(), "now_ist": datetime.now(IST).isoformat(timespec="seconds"),
        "data": ds, "banner": {"level": level, "text": text}, "staleness_days": gap,
        "refresh": st, "plan": {"metrics": {k: v for k, v in (plan_sum.get("metrics") or {}).items()
                                            if k != "forecast_usage"},
                                "params": plan_sum.get("params"), "synthetic": plan_sum.get("synthetic_data")},
        "season": season, "last_ingest": last_ingest, "source_dirs": srcdirs, "checklist": checklist,
        "caches": cache_sizes(paths),
    }


def coverage(paths: Paths, store: Store) -> dict:
    """Per commodity x district: first/last date, rows, sources; plus the monthly table."""
    import duckdb
    if not paths.duckdb.exists():
        return {"rows": [], "monthly": [], "by_source": [], "crops_by_commodity": {}}
    con = duckdb.connect(str(paths.duckdb), read_only=True)
    try:
        cells = con.execute("""
            SELECT commodity, district, min(date) AS first, max(date) AS last, count(*) AS rows,
                   count(DISTINCT market) AS markets, string_agg(DISTINCT source, ',') AS sources,
                   count(arrivals_tonnes) AS arrivals_rows
            FROM prices GROUP BY 1, 2 ORDER BY 1, 2""").df()
        by_source = con.execute("""
            SELECT source, count(*) AS rows, min(date) AS first, max(date) AS last,
                   count(DISTINCT commodity) AS commodities, count(DISTINCT district) AS districts
            FROM prices GROUP BY 1 ORDER BY 2 DESC""").df()
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        monthly = con.execute("""
            SELECT commodity, state, min(month) AS first, max(month) AS last, count(*) AS rows
            FROM prices_monthly GROUP BY 1, 2 ORDER BY 1, 2""").df() if "prices_monthly" in tables \
            else pd.DataFrame()
    finally:
        con.close()
    cfg = store.crops()
    by_c: dict[str, list[str]] = {}
    for k, c in cfg.crops.items():
        if c.commodity:
            by_c.setdefault(c.commodity, []).append(k)
    return {"rows": records(cells), "monthly": records(monthly), "by_source": records(by_source),
            "crops_by_commodity": by_c}


# --------------------------------------------------------------------------
# Crops
# --------------------------------------------------------------------------

CATALOG_COLUMNS = ["crop", "name", "tamil", "aliases", "tier", "category", "multi_year", "price_source",
                   "duration", "duration_days", "soil", "water", "labour", "market_channel", "enabled",
                   "sourced_fields", "label"]


def crops(paths: Paths, store: Store) -> dict:
    from farm.ui import helpers as U
    cfg = store.crops()
    cat = U.catalog_table(cfg)
    rows = records(cat[[c for c in CATALOG_COLUMNS if c in cat.columns]])
    for r in rows:
        c = cfg.crops[r["crop"]]
        r["commodity"] = c.commodity
        r["tier_reason"] = c.tier_reason
        r["has_floor"] = c.has_floor
        r["planting_months"] = sorted(c.planting_months)
        r["unit"] = c.price_unit
        st = U.sources_table(c)
        r["placeholders"] = int((st["status"] == "PLACEHOLDER").sum()) if len(st) else 0
    return {"crops": rows, "defaults": (load_yaml(paths.config / "crops.yaml") or {}).get("defaults", {}),
            "soils": list(SOILS)}


def _editable_fields(entry: dict) -> list[dict]:
    """Numeric leaves of a crop entry the UI may edit: yields, costs, farmgate discount."""
    out = []
    for k, v in entry.items():
        if k.startswith("yield_") and k.endswith("_per_acre") and isinstance(v, dict):
            for irr, x in v.items():
                if isinstance(x, (int, float)) and not isinstance(x, bool):
                    out.append({"path": [k, str(irr)], "value": x, "group": "yield",
                                "label": f"{k.replace('_', ' ')} ({irr})"})
        elif k == "cost_per_acre" and isinstance(v, dict):
            for b, x in v.items():
                if isinstance(x, dict):
                    for bb, y in x.items():
                        if isinstance(y, (int, float)) and not isinstance(y, bool):
                            out.append({"path": [k, str(b), str(bb)], "value": y, "group": "cost",
                                        "label": f"{b}: {bb} (Rs/acre{'/yr' if b == 'recurring' else ''})"})
                elif isinstance(x, (int, float)) and not isinstance(x, bool):
                    out.append({"path": [k, str(b)], "value": x, "group": "cost", "label": f"{b} (Rs/acre)"})
        elif k == "farmgate_discount" and isinstance(v, (int, float)):
            out.append({"path": [k], "value": v, "group": "price", "label": "farm-gate factor (0-1)"})
    return out


def crop_detail(paths: Paths, store: Store, key: str) -> dict:
    from farm.ui import helpers as U
    from farm.web.yaml_edit import read_log
    cfg = store.crops()
    if key not in cfg.crops:
        raise KeyError(key)
    c = cfg.crops[key]
    entry = U.raw_crop_entry(paths, key)
    st = U.sources_table(c)
    return {
        "crop": key, "name": c.display_name, "tamil": c.tamil_name, "tier": c.tier,
        "tier_reason": c.tier_reason, "multi_year": c.multi_year, "price_source": c.price_source,
        "commodity": c.commodity, "unit": c.price_unit, "unit_kind": c.unit_kind,
        "yaml": U.crop_yaml_text(entry), "entry": entry, "sources": records(st),
        "breakeven": {irr: c.breakeven_modal(irr) for irr in ("flood", "drip")},
        "total_cost_per_acre": c.total_cost_per_acre,
        "establishment_cost": c.establishment_cost if c.multi_year else None,
        "yield_units": {irr: c.yield_units(irr) for irr in ("flood", "drip")},
        "farmgate_discount": c.farmgate_discount, "floor": c.floor_for() if c.has_floor else None,
        "editable": _editable_fields(entry), "changes": read_log(paths.config / CROP_LOG, f"crops.{key}", 50),
    }


def edit_crop(paths: Paths, key: str, edits: list[dict], note: str = "") -> list[dict]:
    from farm.web.yaml_edit import EditError, apply_edits
    cfg_path = paths.config / "crops.yaml"
    allowed = {tuple(f["path"]) for f in _editable_fields(
        (load_yaml(cfg_path).get("crops") or {}).get(key) or {})}
    if not allowed:
        raise KeyError(key)
    for e in edits:
        if tuple(str(x) for x in e.get("path") or []) not in allowed:
            raise EditError(f"field {'.'.join(map(str, e.get('path') or []))} is not editable here")
        if e["path"][0] == "farmgate_discount" and not 0 < float(e["value"]) <= 1:
            raise EditError("farm-gate factor must be in (0, 1]")
    return apply_edits(cfg_path, ["crops", key], edits, lambda p: load_crops(p, paths.manual),
                       log_path=paths.config / CROP_LOG, note=note)


# --------------------------------------------------------------------------
# Config: forecast.yaml + crops.yaml defaults
# --------------------------------------------------------------------------

DEFAULTS_HELP = {
    "farmgate_discount": ("Farm-gate factor", "Share of the mandi modal price you actually receive after "
                          "commission, transport and grading losses (0.85 = 85%). Revenue = yield x price x "
                          "this. Crops can override it.", 0.3, 1.0),
    "turnaround_days": ("Turnaround days", "Days of land preparation between two crops on the same plot.",
                        0, 90),
    "harvest_window_pad_days": ("Harvest window padding", "Days added on each side of the harvest window when "
                                "reading historical prices (wider = smoother, less specific).", 0, 60),
    "manual_price_jitter_sigma": ("Manual price jitter", "Log-normal noise added to the sparse annual price "
                                  "series (gloriosa, sugarcane) so a few years do not look certain. 0.25 ~ "
                                  "+/-25%.", 0.0, 1.5),
    "max_multi_year_share": ("Max multi-year share", "Cap on the share of acreage that multi-year crops may "
                             "take when they are allowed in the plan.", 0.0, 1.0),
}


def get_settings(paths: Paths) -> dict:
    from farm.web.yaml_edit import read_log
    fs = load_forecast_settings(paths)
    raw = load_yaml(paths.config / "crops.yaml") or {}
    return {"forecast": {"use_weather": fs.use_weather, "margin": fs.margin, "min_origins": fs.min_origins,
                         "horizons": list(fs.horizons)},
            "forecast_yaml": (paths.config / "forecast.yaml").read_text(encoding="utf-8")
            if (paths.config / "forecast.yaml").exists() else "",
            "defaults": raw.get("defaults", {}),
            "defaults_help": {k: {"label": v[0], "help": v[1], "min": v[2], "max": v[3]}
                              for k, v in DEFAULTS_HELP.items()},
            "simulate_defaults": {"yield_cv": 0.15, "draws": 4000, "restarts": 30},
            "changes": read_log(paths.config / CROP_LOG, "defaults", 50)}


def validate_forecast_settings(d: dict) -> list[str]:
    errs = []
    if not isinstance(d.get("use_weather"), bool):
        errs.append("use_weather must be true or false")
    try:
        m = float(d.get("margin"))
        if not 0 <= m <= 0.5:
            errs.append("margin must be between 0 and 0.5 (0.05 = 5%)")
    except (TypeError, ValueError):
        errs.append("margin must be a number")
    try:
        mo = int(d.get("min_origins"))
        if not 1 <= mo <= 240:
            errs.append("min_origins must be between 1 and 240")
    except (TypeError, ValueError):
        errs.append("min_origins must be a whole number")
    hz = d.get("horizons")
    if not isinstance(hz, list) or not hz or any(not isinstance(h, int) or not 1 <= h <= 9 for h in hz):
        errs.append("horizons must be a non-empty list of whole months between 1 and 9")
    return errs


def put_forecast_settings(paths: Paths, d: dict) -> dict:
    """Rewrite the ``forecast:`` keys of config/forecast.yaml in place (comments kept)."""
    from farm.web.yaml_edit import EditError
    errs = validate_forecast_settings(d)
    if errs:
        raise EditError("; ".join(errs))
    p = paths.config / "forecast.yaml"
    text = p.read_text(encoding="utf-8") if p.exists() else "forecast:\n"
    lines = text.splitlines()
    vals = {"use_weather": "true" if d["use_weather"] else "false", "margin": repr(float(d["margin"])),
            "min_origins": str(int(d["min_origins"])),
            "horizons": "[" + ", ".join(str(h) for h in sorted(set(d["horizons"]))) + "]"}
    if not any(ln.startswith("forecast:") for ln in lines):
        lines.append("forecast:")
    for k, v in vals.items():
        done = False
        for i, ln in enumerate(lines):
            if ln.startswith(f"  {k}:"):
                rest = ln.split(":", 1)[1]
                cm = rest.find(" #")
                lines[i] = f"  {k}: {v}" + (rest[cm:] if cm >= 0 else "")
                done = True
                break
        if not done:
            lines.append(f"  {k}: {v}")
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        chk = (yaml.safe_load(tmp.read_text()) or {}).get("forecast") or {}
        if validate_forecast_settings({**chk, "horizons": chk.get("horizons")}):
            raise EditError("written file did not validate")
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(p)
    return get_settings(paths)["forecast"]


def put_defaults(paths: Paths, values: dict, note: str = "") -> list[dict]:
    from farm.web.yaml_edit import EditError, apply_edits
    edits = []
    for k, v in values.items():
        if k not in DEFAULTS_HELP:
            raise EditError(f"{k} is not an editable default")
        lo, hi = DEFAULTS_HELP[k][2], DEFAULTS_HELP[k][3]
        try:
            fv = float(v)
        except (TypeError, ValueError):
            raise EditError(f"{k} must be a number") from None
        if not lo <= fv <= hi:
            raise EditError(f"{DEFAULTS_HELP[k][0]} must be between {lo} and {hi}")
        edits.append({"path": [k], "value": fv})
    return apply_edits(paths.config / "crops.yaml", ["defaults"], edits,
                       lambda p: load_crops(p, paths.manual), log_path=paths.config / CROP_LOG, note=note)


# --------------------------------------------------------------------------
# Prices / seasonality
# --------------------------------------------------------------------------


def prices(paths: Paths, store: Store, crop_keys: list[str], districts: list[str] | None, freq: str,
           start: str | None, end: str | None) -> dict:
    from farm.ui import helpers as U
    cfg = store.crops()
    data = store.prices()
    df = data.df if data is not None else pd.DataFrame(columns=["commodity", "district", "date", "market"])
    unknown = [k for k in crop_keys if k not in cfg.crops]
    crop_keys = [k for k in crop_keys if k in cfg.crops]
    ml_all = store.monthly_long()
    views = [U.crop_price_view(cfg, df, paths, k, ml_all) for k in crop_keys]
    out_views = []
    for v in views:
        c = cfg.crops[v.crop]
        t = v.table
        if v.kind == "mandi_no_rows" and t is not None:
            t = t.groupby("month", as_index=False)["modal_price"].median()
        out_views.append({"crop": v.crop, "name": c.display_name, "kind": v.kind, "note": v.note,
                          "commodity": v.commodity, "table": records(t) if t is not None else [],
                          "floor": c.floor_for() if c.has_floor else None, "unit": c.price_unit})
    sel = sorted({v.commodity for v in views if v.kind == "mandi"})
    dists = sorted(df.loc[df["commodity"].isin(sel), "district"].dropna().unique().tolist()) if sel else []
    if districts:          # ignore districts these crops have no rows for (all unknown -> all districts)
        districts = [x for x in districts if x in dists] or None
    ml = ml_all[ml_all["commodity"].isin(sel)] if not ml_all.empty and sel else pd.DataFrame()
    s = pd.DataFrame()
    if sel:
        if freq == "long" and not ml.empty:
            s = ml.rename(columns={"month": "date"}).copy()
            s["series"] = s["commodity"] + " @ " + s["state"]
            s = s.groupby(["series", "commodity", "date"], as_index=False)[
                ["modal_price", "min_price", "max_price", "arrivals_tonnes"]].median()
            s["district"] = "state"
        else:
            s = U.price_series(df, sel, districts or None, "monthly" if freq == "monthly" else "daily")
    full = s
    if len(s):
        if start:
            s = s[s["date"] >= pd.Timestamp(start)]
        if end:
            s = s[s["date"] <= pd.Timestamp(end)]
    si = pd.DataFrame()
    if sel:
        idx = store.season_index()
        if idx.empty and len(df):
            from farm.analysis.seasonality import seasonal_index
            idx = seasonal_index(df[df["commodity"].isin(sel)])
        si = U.seasonal_index_for(idx, df, sel, districts or None)
    yoy = U.yoy_table(full) if len(full) else pd.DataFrame()
    return {"views": out_views, "unknown": unknown, "commodities": sel, "districts": dists,
            "districts_used": districts or [],
            "has_long_history": not ml.empty, "series": records(s), "seasonal_index": records(si),
            "yoy": records(yoy), "synthetic": bool(data.is_synthetic) if data is not None else False,
            "has_db": data is not None,
            "date_range": [clean(full["date"].min()), clean(full["date"].max())] if len(full) else None}


def seasonality(paths: Paths, store: Store, commodities: list[str] | None) -> dict:
    idx = store.season_index()
    p = paths.reports / "seasonality_summary.csv"
    summ = pd.read_csv(p) if p.exists() else pd.DataFrame()
    if commodities:
        idx = idx[idx["commodity"].isin(commodities)] if len(idx) else idx
        summ = summ[summ["commodity"].isin(commodities)] if len(summ) else summ
    agg = pd.DataFrame()
    if len(summ):
        agg = summ.groupby(["commodity"]).agg(
            markets=("market", "nunique"), peak_month=("peak_month", lambda s: s.mode().iat[0]),
            trough_month=("trough_month", lambda s: s.mode().iat[0]),
            peak_to_trough=("peak_to_trough", "median"), yoy_log_std=("yoy_log_std", "median")).reset_index()
    med = idx.groupby(["commodity", "month"], as_index=False)["index"].median() if len(idx) else pd.DataFrame()
    return {"summary": records(agg), "index": records(med),
            "generated": datetime.fromtimestamp(_mtime(p)).isoformat(timespec="seconds") if p.exists() else None}


# --------------------------------------------------------------------------
# Harvest window
# --------------------------------------------------------------------------


def harvest(paths: Paths, store: Store, crop_key: str, plant: date, irrigation: str = "flood",
            method: str = "blend", yield_units: float | None = None, cost: float | None = None) -> dict:
    from farm.pipeline import load_forecast_source
    from farm.ui import helpers as U
    cfg = store.crops()
    if crop_key not in cfg.crops:
        raise KeyError(crop_key)
    data = store.prices()
    df = data.df if data is not None else pd.DataFrame(
        columns=["date", "commodity", "district", "market", "variety", "modal_price", "state"])
    c0 = cfg.crops[crop_key]
    v = U.harvest_view(df, cfg, store.markets(), crop_key, plant, irrigation, yield_units=yield_units,
                       cost=cost, method=method, forecast=load_forecast_source(paths, method))
    d = v.dist
    hf = U.harvest_frame(v)
    hist = []
    if len(v.prices) >= 2:
        lo, hi = float(np.min(v.prices)), float(np.max(v.prices))
        nb = int(min(10, max(4, round(math.sqrt(len(v.prices)) * 2))))
        if hi > lo:
            edges = np.linspace(lo, hi, nb + 1)
            idx = np.clip(np.searchsorted(edges, v.prices, side="right") - 1, 0, nb - 1)
            for b in range(nb):
                m = idx == b
                hist.append({"from": edges[b], "to": edges[b + 1], "mid": (edges[b] + edges[b + 1]) / 2,
                             "weight": float(v.weights[m].sum()), "count": int(m.sum()),
                             "labels": [v.labels[i] for i in np.where(m)[0]]})
    unit_y = "nos" if c0.unit_kind == "count" else "quintals"
    return {
        "crop": crop_key, "name": c0.display_name, "plant": plant.isoformat(), "irrigation": irrigation,
        "method": method, "price_source": c0.price_source, "unit": c0.price_unit,
        "planting_months": sorted(c0.planting_months), "month_ok": plant.month in c0.planting_months,
        "multi_year": c0.multi_year, "farmgate_discount": c0.farmgate_discount,
        "dist": clean(d.row()), "yearly": records(hf), "histogram": hist,
        "breakeven": v.breakeven, "expected_margin": v.expected_margin, "p10_margin": v.p10_margin,
        "p90_margin": v.p90_margin, "prob_loss": v.prob_loss, "per_plot": v.per_plot, "plot_acres": v.plot_acres,
        "defaults": {"yield_units": c0.yield_units(irrigation), "yield_unit": unit_y,
                     "cost": c0.total_cost_per_acre,
                     "establishment_cost": c0.establishment_cost if c0.multi_year else None},
        "used": {"yield_units": v.crop.yield_units(irrigation), "cost": v.crop.total_cost_per_acre},
        "synthetic": bool(data.is_synthetic) if data is not None else False, "has_db": data is not None,
    }


# --------------------------------------------------------------------------
# Forecast
# --------------------------------------------------------------------------


def forecast(paths: Paths, store: Store, crop: str | None, scope: str | None) -> dict:
    from farm.forecast import MAX_H
    from farm.forecast.backtest import verdict
    from farm.forecast.predict import load_forecast, load_selection
    from farm.ui import helpers as U
    cfg = store.crops()
    fc = load_forecast(paths.reports)
    sel = load_selection(paths.reports)
    mp = paths.reports / "forecast_backtest.parquet"
    met = pd.read_parquet(mp) if mp.exists() else pd.DataFrame()
    wp = paths.reports / "forecast_weather_comparison.parquet"
    wc = pd.read_parquet(wp) if wp.exists() else pd.DataFrame()
    labels = U.crop_options(cfg)
    crops_avail = [k for k in labels if len(fc) and k in set(fc["crop"])]
    out: dict = {"has_forecast": not fc.empty, "has_backtest": not met.empty, "crops": [
        {"crop": k, "label": labels[k]} for k in crops_avail], "max_h": MAX_H,
        "rules": (sel or {}).get("rules"), "selection_generated": (sel or {}).get("generated_at"),
        "selection_config": (sel or {}).get("config"), "weather": (sel or {}).get("weather"),
        "synthetic": (sel or {}).get("synthetic_data"), "folds": len((sel or {}).get("folds") or []),
        "backtest_seconds": (sel or {}).get("seconds"), "today": today_ist().isoformat()}
    if fc.empty:
        return out
    origin = pd.Timestamp(fc["origin"].max())
    lag = int(fc["lag_months"].iat[0])
    status_ = fc["crop_status"].iat[0]
    out.update(origin=origin.strftime("%Y-%m"), lag_months=lag, crop_status=status_,
               beyond="beyond" in str(status_),
               tested_until=(origin + pd.DateOffset(months=MAX_H)).strftime("%Y-%m"))
    if crop is None or crop not in crops_avail:
        crop = "small_onion" if "small_onion" in crops_avail else (crops_avail[0] if crops_avail else None)
    if crop is None:
        return out
    scopes = U.forecast_scopes(fc, crop)
    if scope not in scopes:
        scope = scopes[0] if scopes else None
    commodity = cfg.crops[crop].commodity
    fan = U.forecast_fan(fc, crop, scope) if scope else pd.DataFrame()
    hist = pd.DataFrame()
    try:
        panel = store.panel(commodity)
        hist = panel[(panel["scope"] == scope)].dropna(subset=["price"])
        hist = hist[hist["month"] >= origin - pd.DateOffset(months=36)][["month", "price"]]
    except Exception:  # noqa: BLE001 - no db: show the fan alone
        hist = pd.DataFrame()
    bt_pooled = U.backtest_table(met, sel, commodity, None)
    bt_scope = U.backtest_table(met, sel, commodity, scope)
    ch = ((sel or {}).get("choices") or {}).get(commodity, {})
    choices = [{"horizon": int(h), "model": v["model"], "reason": v["reason"], "evidence": v.get("evidence")}
               for h, v in sorted(ch.items(), key=lambda kv: int(kv[0]))]
    wcmp = pd.DataFrame()
    if len(wc):
        wcmp = wc[wc["commodity"].isin([commodity, "ALL"])]
    from_today = fc[(fc["crop"] == crop) & (fc["scope"] == scope) & (fc["kind"] == "from_today")] \
        if "kind" in fc else pd.DataFrame()
    out.update(crop=crop, scope=scope, scopes=scopes, commodity=commodity,
               floor=cfg.crops[crop].floor_for() if cfg.crops[crop].has_floor else None,
               fan=records(fan), history=records(hist), from_today=records(
                   from_today[["target_month", "horizon", "model", "q10", "q50", "q90", "label",
                               "months_ahead_of_today"]].sort_values("target_month") if len(from_today) else None),
               backtest_pooled=records(bt_pooled), backtest_scope=records(bt_scope), choices=choices,
               verdict=verdict(ch) if ch else None, weather_comparison=records(wcmp))
    return out


# --------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------


def _plan_payload(plan: pd.DataFrame, summary: dict, start: date | None = None, horizon: int | None = None,
                  cap: float | None = None) -> dict:
    from farm.ui import helpers as U
    if plan is None or plan.empty:
        return {"rows": [], "table": [], "gantt": [], "labour": [], "mix": [], "metrics": summary.get("metrics", {}),
                "params": summary.get("params", {})}
    prm = summary.get("params") or {}
    start = start or U.default_horizon_start(summary)
    horizon = horizon or int(prm.get("horizon_days", 365))
    lab = U.labour_series(plan, start, horizon)
    lab = lab.iloc[::3] if len(lab) > 200 else lab
    m = {k: v for k, v in (summary.get("metrics") or {}).items() if k != "forecast_usage"}
    return {"rows": records(plan), "table": records(U.plan_table(plan)), "gantt": records(U.gantt_frame(plan)),
            "labour": records(lab), "mix": records(U.crop_mix(plan)), "metrics": m,
            "forecast_usage": (summary.get("metrics") or {}).get("forecast_usage"),
            "params": prm, "labour_cap": cap if cap is not None else prm.get("labour_cap_acres"),
            "start": start.isoformat(), "horizon_days": horizon}


def plan(paths: Paths, store: Store) -> dict:
    from farm.ui import helpers as U
    p, s = U.load_plan(paths)
    out = _plan_payload(p, s)
    out["synthetic"] = s.get("synthetic_data")
    out["generated"] = datetime.fromtimestamp(_mtime(paths.reports / "plan.csv")).isoformat(timespec="seconds") \
        if (paths.reports / "plan.csv").exists() else None
    out["plots"] = [{"id": pl.id, "acres": pl.acres, "soil": pl.soil} for pl in store.plots()]
    return out


def runs_dir(paths: Paths) -> Path:
    return paths.reports / PLAN_RUNS


def list_runs(paths: Paths) -> list[dict]:
    d = runs_dir(paths)
    if not d.exists():
        return []
    out = []
    for r in sorted((x for x in d.iterdir() if x.is_dir()), reverse=True):
        meta = {}
        if (r / "meta.json").exists():
            try:
                meta = json.loads((r / "meta.json").read_text())
            except ValueError:
                meta = {}
        summ = {}
        if (r / "plan_summary.json").exists():
            try:
                summ = json.loads((r / "plan_summary.json").read_text())
            except ValueError:
                summ = {}
        out.append({"id": r.name, **meta, "metrics": {k: v for k, v in (summ.get("metrics") or {}).items()
                                                      if k != "forecast_usage"},
                    "params": summ.get("params")})
    return out


def save_run(paths: Paths, res, params, synthetic: bool, saved_as_current: bool, job_id: str,
             label: str = "") -> str:
    from farm.analysis import simulate as SIM
    rid = f"{datetime.now():%Y%m%d-%H%M%S}-{job_id}"
    d = runs_dir(paths) / rid
    d.mkdir(parents=True, exist_ok=True)
    SIM.save_result(res, d, synthetic)
    try:
        SIM.plot_calendar(res, params, d / "calendar.png", "SYNTHETIC DATA" if synthetic else "")
    except Exception:  # noqa: BLE001 - the chart is optional here
        pass
    (d / "meta.json").write_text(json.dumps({"created_at": datetime.now().isoformat(timespec="seconds"),
                                             "saved_as_current": saved_as_current, "job_id": job_id,
                                             "label": label}))
    runs = sorted(x for x in runs_dir(paths).iterdir() if x.is_dir())
    for old in runs[:-20]:
        shutil.rmtree(old, ignore_errors=True)
    return rid


def run_payload(paths: Paths, rid: str) -> dict:
    d = runs_dir(paths) / rid
    if not d.is_dir() or "/" in rid or ".." in rid:
        raise KeyError(rid)
    p = pd.read_csv(d / "plan.csv", parse_dates=["plant", "harvest_from", "harvest_to"]) \
        if (d / "plan.csv").exists() else pd.DataFrame()
    s = json.loads((d / "plan_summary.json").read_text()) if (d / "plan_summary.json").exists() else {}
    meta = json.loads((d / "meta.json").read_text()) if (d / "meta.json").exists() else {}
    return {"id": rid, **meta, **_plan_payload(p, s)}


def promote_run(paths: Paths, rid: str) -> None:
    d = runs_dir(paths) / rid
    if not d.is_dir() or "/" in rid or ".." in rid:
        raise KeyError(rid)
    for f in ("plan.csv", "plan_summary.json", "calendar.png"):
        if (d / f).exists():
            shutil.copy2(d / f, paths.reports / f)
    meta_p = d / "meta.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
    meta["saved_as_current"] = True
    meta_p.write_text(json.dumps(meta))


def compare_runs(paths: Paths) -> dict:
    runs = list_runs(paths)[:2]
    return {"runs": [run_payload(paths, r["id"]) for r in runs]}


def score_calendar(paths: Paths, store: Store, cal: pd.DataFrame, method: str = "empirical") -> dict:
    from farm.pipeline import SimOptions, load_forecast_source
    from farm.ui import helpers as U
    cfg, plots = store.crops(), store.plots()
    errs = U.validate_calendar(cal, cfg, plots)
    if errs:
        return {"errors": errs}
    data = store.prices()
    if data is None:
        return {"errors": ["no database yet - generate or ingest data first"]}
    opts = SimOptions(start=pd.to_datetime(cal["plant"]).min().date(), price_method=method)
    p = opts.params()
    from farm.analysis import simulate as SIM
    cal = cal.assign(plot=cal["plot"].astype(str), crop=cal["crop"].astype(str))
    m, sp = SIM.evaluate_calendar(data.df, cfg, plots, store.markets(), p, cal, return_plan=True,
                                  forecast=load_forecast_source(paths, method))
    out = _plan_payload(sp, {"metrics": m, "params": {k: clean(v) for k, v in asdict(p).items()}},
                        start=p.start, horizon=p.horizon_days, cap=None)
    out["errors"] = []
    return out


# --------------------------------------------------------------------------
# Plots
# --------------------------------------------------------------------------


def plots(paths: Paths, store: Store) -> dict:
    from farm.ui import helpers as U
    df, ws = U.plots_table(paths.config / "plots.yaml")
    raw = load_yaml(paths.config / "plots.yaml") or {}
    plan_df, _ = U.load_plan(paths)
    assigned: dict[str, dict] = {}
    if len(plan_df):
        today = pd.Timestamp(today_ist())
        for pid, g in plan_df.sort_values("plant").groupby("plot"):
            cur = g[(g["plant"] <= today) & (g["harvest_to"] >= today)]
            nxt = g[g["plant"] > today]
            assigned[str(pid)] = {"current": cur["crop"].iat[0] if len(cur) else None,
                                  "next": nxt["crop"].iat[0] if len(nxt) else None,
                                  "next_plant": clean(nxt["plant"].iat[0]) if len(nxt) else None,
                                  "crops": g["crop"].tolist()}
    return {"plots": records(df), "water_sources": raw.get("water_sources") or {}, "soils": list(SOILS),
            "assigned": assigned, "total_acres": float(df["acres"].sum()) if len(df) else 0.0}


def save_plots(paths: Paths, rows: list[dict]) -> dict:
    from farm.ui import helpers as U
    df = pd.DataFrame(rows, columns=U.PLOT_COLUMNS)
    _, ws = U.plots_table(paths.config / "plots.yaml")
    errs = U.validate_plots(df, ws)
    if errs:
        raise ValueError("; ".join(errs))
    U.save_plots(paths.config / "plots.yaml", df)
    return {"saved": len(df)}


# --------------------------------------------------------------------------
# Weather
# --------------------------------------------------------------------------


def weather(paths: Paths, store: Store) -> dict:
    from farm.ingest import weather as W
    from farm.ui import helpers as U
    wc = W.load_weather_config(paths.config / "weather_points.yaml")
    farm = wc.by_key[wc.fallback]
    fc, meta = store.weather_forecast(farm.lat, farm.lon)
    adv = U.field_advisory(fc) if len(fc) else []
    monthly, daily, src, pt = store.weather_history()
    rv = U.rain_vs_normal(daily, monthly, pt)
    season = U.season_anomaly(daily, monthly, pt)
    m = monthly[monthly["point"] == pt].sort_values("month").tail(24) if len(monthly) else pd.DataFrame()
    # season-to-date anomaly for the last 8 seasons (Oct-Dec, Jan-Feb, Mar-May, Jun-Sep)
    seasons = []
    if len(daily):
        end = daily.dropna(subset=["rain_mm"])["date"].max()
        if pd.notna(end):
            cur = pd.Timestamp(end)
            for _ in range(8):
                s = U.season_anomaly(daily, monthly, pt, end=cur.date())
                if not s:
                    break
                seasons.append(s)
                cur = pd.Timestamp(s["start"]) - pd.Timedelta(days=1)
    return {"point": {"key": pt, "lat": farm.lat, "lon": farm.lon, "name": getattr(farm, "name", pt)},
            "forecast": records(fc), "forecast_meta": meta, "advisory": adv, "rules": U.ADVISORY_RULES,
            "history_source": src, "rain_vs_normal": records(rv), "season": season,
            "season_line": U.season_line(season, src), "monthly": records(
                m[[c for c in ("month", "rain_mm", "normal_rain_mm", "rain_anom", "rainy_days", "tmax", "et0")
                   if c in m.columns]] if len(m) else None),
            "seasons": clean(seasons)}


# --------------------------------------------------------------------------
# Docs, ingest plan, CSV upload
# --------------------------------------------------------------------------


def docs_list(paths: Paths) -> list[dict]:
    out = [{"name": "README", "path": "README.md", "title": "README"}] if (paths.root / "README.md").exists() else []
    for p in sorted((paths.root / "docs").glob("*.md")):
        first = next((ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.startswith("#")), p.stem)
        out.append({"name": p.stem, "path": f"docs/{p.name}", "title": first.lstrip("# ").strip()})
    return out


def doc_text(paths: Paths, name: str) -> str:
    allowed = {d["name"]: d["path"] for d in docs_list(paths)}
    if name not in allowed:
        raise KeyError(name)
    return (paths.root / allowed[name]).read_text(encoding="utf-8")


def ingest_plan(paths: Paths, profile: str = "quick", workers: int = 4, rate: float | None = None,
                full_refetch: bool = False) -> dict:
    """Dry run: how many CEDA requests a quick/full ingest would make now, and the ETA."""
    from farm.ingest import ceda as C
    from farm.ingest import weather as W
    today = date.today()
    cc = C.load_ceda_config(paths.config / "ceda_ids.yaml")
    policy = C.CachePolicy(recent_days=C.REFRESH_RECENT_DAYS, max_age_hours=20.0, force=full_refetch)
    start = date(2015, 1, 1)
    full_plan = C.plan_profile(cc, paths, "full", start, today)
    scope_keys = set(C.plan_profile(cc, paths, profile, start, today))
    r = C.rate_from_args(rate, None)
    plan = C.run_ingest(paths, start, today, dry_run=True, progress=lambda m: None, specs=full_plan,
                        fetch_scope=lambda s: s in scope_keys, policy=policy, rate=r, workers=workers,
                        today=today)
    try:
        wplan = W.plan(paths, force=full_refetch)
        w = {"requests": len(wplan), "to_fetch": int(sum(x["fetch"] for x in wplan))}
    except Exception as exc:  # noqa: BLE001
        w = {"error": str(exc)}
    return {"profile": profile, "requests": plan["requests"], "to_fetch": plan["requests_not_cached"],
            "eta_minutes": plan["estimated_minutes"], "eta_minutes_serial": plan["estimated_minutes_serial"],
            "workers": workers, "rate": r, "by_endpoint": plan["by_endpoint"], "weather": w,
            "base_url": cc.base_url}


def import_upload(paths: Paths, store: Store, filename: str, content: bytes, state: str = "TN",
                  fmt: str = "auto", arrivals_unit: str = "tonnes") -> dict:
    """Save an uploaded export under data/raw/agmarknet/uploads/ and run the `--from-csv` import."""
    from farm.config import load_ids
    from farm.ingest.csv_import import import_file
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in Path(filename or "upload.csv").name)
    safe = safe.lstrip(".") or "upload.csv"
    up = paths.raw / "agmarknet" / "uploads"
    up.mkdir(parents=True, exist_ok=True)
    dest = up / f"{datetime.now():%Y%m%d-%H%M%S}_{safe}"
    dest.write_bytes(content)
    ids = load_ids(paths.config / "agmarknet_ids.yaml")
    df = import_file(dest, state=state, fmt=fmt, ids=ids, arrivals_unit=arrivals_unit)
    out_dir = paths.parquet / "csv_import"
    out_dir.mkdir(parents=True, exist_ok=True)
    pq = out_dir / f"{dest.stem}.parquet"
    df.to_parquet(pq, index=False)
    cfg = store.crops()
    known = {c.commodity for c in cfg.crops.values() if c.commodity}
    comms = sorted(df["commodity"].dropna().unique().tolist()) if len(df) else []
    return {"saved_as": str(dest.relative_to(paths.root)), "parquet": str(pq.relative_to(paths.root)),
            "rows": int(len(df)), "commodities": comms, "unmapped": [c for c in comms if c not in known],
            "markets": int(df["market"].nunique()) if len(df) else 0,
            "districts": sorted(df["district"].dropna().unique().tolist())[:20] if len(df) else [],
            "varieties": sorted(df["variety"].dropna().astype(str).unique().tolist())[:20] if len(df) else [],
            "first": clean(df["date"].min()) if len(df) else None,
            "last": clean(df["date"].max()) if len(df) else None}


def uploads(paths: Paths) -> list[dict]:
    out = []
    for p in sorted((paths.parquet / "csv_import").glob("*.parquet")) if (paths.parquet / "csv_import").exists() else []:
        try:
            df = pd.read_parquet(p, columns=["date", "commodity", "market"])
            out.append({"file": p.name, "rows": len(df), "first": clean(df["date"].min()),
                        "last": clean(df["date"].max()),
                        "commodities": sorted(df["commodity"].dropna().unique().tolist())[:10]})
        except Exception as exc:  # noqa: BLE001
            out.append({"file": p.name, "error": str(exc)})
    return out
