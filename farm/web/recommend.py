""""What should I plant next?" and "Needs your attention" for the web UI's Today page.

:func:`recommend` ranks every enabled sub-annual crop for each of the next N planting
months, per soil (red / clay), by expected margin per acre. It builds the options with the
same code the optimiser uses (:class:`farm.analysis.simulate.PriceBook` +
:func:`farm.analysis.simulate.make_option`, i.e. the harvest-window price per historical
year, blended with the backtested forecast where that applies), so a card's numbers match
what ``farm simulate`` would score for the same planting.

:func:`attention` lists the things to fix, each with the action that fixes it.
"""

from __future__ import annotations

import json
import statistics
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from farm.config import Paths

SLOT_DAYS = (1, 8, 15, 22)
WINDOW_FRACTION = 0.9      # slots within 90% of the best slot's margin form the planting window
TOP_N = 5
#: an incremental ingest re-fetches recent chunks older than this (farm.ingest.ceda CachePolicy)
INGEST_STALE_HOURS = 20.0
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


def month_starts(start: date, n: int) -> list[date]:
    out, y, m = [], start.year, start.month
    for _ in range(n):
        out.append(date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _month_span(a: date, b: date) -> str:
    if (a.year, a.month) == (b.year, b.month):
        return MON[a.month - 1]
    return f"{MON[a.month - 1]}–{MON[b.month - 1]}"


def _season_index(paths: Paths, store) -> dict[str, dict[int, float]]:
    """{commodity: {month: median seasonal index over markets}} from reports/seasonality_index.csv."""
    idx = store.season_index()
    if idx is None or idx.empty:
        return {}
    med = idx.groupby(["commodity", "month"])["index"].median()
    out: dict[str, dict[int, float]] = {}
    for (c, m), v in med.items():
        out.setdefault(str(c), {})[int(m)] = float(v)
    return out


def _harvest_months(hs: date, he: date) -> list[int]:
    ms, d = [], date(hs.year, hs.month, 1)
    while d <= he:
        ms.append(d.month)
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return ms


def _season_phrase(si: dict[int, float] | None, hs: date, he: date) -> str:
    span = _month_span(hs, he)
    if not si:
        return f"harvest in {span}"
    ms = _harvest_months(hs, he)
    vals = [si[m] for m in ms if m in si]
    if not vals:
        return f"harvest in {span}"
    v = float(np.mean(vals))
    if v >= 1.08:
        return f"harvest lands in the {span} price peak (seasonal index {v:.2f})"
    if v <= 0.92:
        return f"harvest lands in the {span} seasonal low (index {v:.2f})"
    return f"harvest in {span}, near-average season prices (index {v:.2f})"


def _real_year_margins(book, crop, plant: date, irrigation: str) -> np.ndarray:
    """Per-acre margin in each historical year that actually has harvest-window prices
    (no NaN filling), floored like the optimiser's prices."""
    from farm.analysis.harvest_dist import harvest_window, safe_date
    wm = book.series.get(crop.key)
    if wm is None:
        return np.zeros(0)
    pad = book.cfg.harvest_window_pad_days
    v = np.array([wm.median(*harvest_window(safe_date(y, plant.month, plant.day), crop, pad))
                  for y in book.years], dtype=float)
    v = v[np.isfinite(v)]
    if crop.has_floor and len(v):
        hs, he = harvest_window(plant, crop, pad)
        v = crop.apply_floor(v, hs + (he - hs) / 2)
    q = crop.yield_units(irrigation) * crop.farmgate_discount
    return q * v - crop.total_cost_per_acre


def _method_label(book, crop, plant: date) -> tuple[str, str]:
    """(short label, why) for the price model used for this planting."""
    from farm.analysis.harvest_dist import harvest_window
    if crop.price_source == "manual_annual":
        return "manual annual series", f"{len(crop.manual_prices)} years of hand-entered prices"
    if crop.price_source == "scenario":
        return "scenario table", f"{len(crop.scenarios)} price scenarios with probabilities"
    if book.method == "empirical" or book.forecast is None:
        return "history", "harvest-window mandi prices in past years"
    from farm.forecast.integrate import harvest_mid
    hs, he = harvest_window(plant, crop, book.cfg.harvest_window_pad_days)
    pick = book.forecast.pick(crop.key, harvest_mid(hs, he))
    if pick.use:
        return f"{book.method}: forecast + history", f"{pick.model} forecast at h={pick.horizon}, rank-mapped onto past years"
    return "history", f"forecast not used ({pick.reason})"


def _placeholder_costs(crop) -> bool:
    return "cost" not in (crop.sources or {})


def compute(paths: Paths, store, months: int = 3, irrigation: str = "flood", method: str = "blend",
            start: date | None = None, max_ploss: float | None = None, top: int = TOP_N) -> dict:
    """Uncached computation of :func:`recommend` (all options, every soil)."""
    from farm.analysis import simulate as SIM
    from farm.analysis.harvest_dist import harvest_window
    from farm.pipeline import default_plan_start, load_forecast_source
    from farm.web.services import today_ist
    t0 = time.perf_counter()
    cfg = store.crops()
    data = store.prices()
    plots = store.plots()
    if data is None:
        return {"has_db": False, "months": [], "seconds": 0.0}
    start = start or default_plan_start(today_ist())
    crops = cfg.enabled(include_multi_year=False)
    fc = load_forecast_source(paths, method)
    book = SIM.PriceBook(data.df, cfg, store.markets(), crops=crops, method=method, forecast=fc)
    si = _season_index(paths, store)
    acres_by_soil: dict[str, float] = {}
    for soil in ("red", "clay"):
        a = [p.acres for p in plots if p.soil == soil]
        acres_by_soil[soil] = float(statistics.median(a)) if a else 0.3
    n_plots = {soil: sum(1 for p in plots if p.soil == soil) for soil in ("red", "clay")}
    out_months = []
    seed = 7
    for m0 in month_starts(start, months):
        cands = []
        for key, crop in crops.items():
            if m0.month not in crop.planting_months:
                continue
            need = SIM.MIN_YEARS if crop.price_source == "agmarknet" else 2
            slots = []
            for d in SLOT_DAYS:
                plant = date(m0.year, m0.month, d)
                if book.evidence(crop, plant) < need:
                    continue
                o = SIM.make_option(book, crop, plant, irrigation, seed)
                seed += 31
                slots.append(o)
            if not slots:
                continue
            best = max(slots, key=lambda o: o.mean)
            good = [o for o in slots if o.mean >= best.mean - abs(best.mean) * (1 - WINDOW_FRACTION)]
            w0, w1 = min(o.plant for o in good), max(o.plant for o in good)
            m = best.margin_per_acre
            ploss = float(np.mean(m < 0)) if len(m) else None
            hs, he = harvest_window(best.plant, crop, 0)
            label, why = _method_label(book, crop, best.plant)
            if crop.price_source == "agmarknet":
                yr = _real_year_margins(book, crop, best.plant, irrigation)
                n_up, n_all = int((yr > 0).sum()), int(len(yr))
                evidence = f"{n_up} of {n_all} years above breakeven"
            else:
                n_up = n_all = None
                evidence = f"{ploss * 100:.0f}% of simulated draws lose money" if ploss is not None else ""
            reason = f"{_season_phrase(si.get(crop.commodity or ''), hs, he)}; {evidence}"
            cands.append({
                "crop": key, "name": crop.display_name, "tamil": crop.tamil_name, "tier": crop.tier,
                "category": crop.category, "soil_ok": list(crop.soil_ok),
                "plant": best.plant.isoformat(), "window_from": w0.isoformat(), "window_to": w1.isoformat(),
                "harvest_from": hs.isoformat(), "harvest_to": he.isoformat(),
                "duration_days": crop.duration_days,
                "exp_margin_per_acre": best.mean, "p10_per_acre": best.p10, "prob_loss": ploss,
                "years_above_breakeven": n_up, "years": n_all, "reason": reason,
                "method": label, "method_detail": why, "price_source": crop.price_source,
                "placeholder_costs": _placeholder_costs(crop),
                "cost_per_acre": crop.total_cost_per_acre, "breakeven": crop.breakeven_modal(irrigation),
                "unit": crop.price_unit,
            })
        cands.sort(key=lambda c: -c["exp_margin_per_acre"])
        out_months.append({"month": m0.isoformat()[:7], "label": f"{MON[m0.month - 1]} {m0.year}",
                           "candidates": cands})
    return {"has_db": True, "synthetic": bool(data.is_synthetic), "start": start.isoformat(),
            "irrigation": irrigation, "method": method, "months_raw": out_months,
            "plot_acres": acres_by_soil, "n_plots": n_plots,
            "forecast_origin": fc.origin.strftime("%Y-%m") if fc is not None and fc.origin is not None else None,
            "seconds": round(time.perf_counter() - t0, 2)}


def shape(raw: dict, max_ploss: float | None, top: int = TOP_N) -> dict:
    """Split the cached candidates per soil, apply the downside filter and cut to ``top``."""
    if not raw.get("has_db"):
        return {**raw, "months": []}
    months = []
    acres = raw["plot_acres"]
    for mo in raw["months_raw"]:
        soils = {}
        for soil in ("red", "clay"):
            fit = [c for c in mo["candidates"] if soil in c["soil_ok"]]
            kept = [c for c in fit if max_ploss is None or c["prob_loss"] is None or c["prob_loss"] <= max_ploss]
            pa = acres.get(soil, 0.3)
            soils[soil] = {
                "plot_acres": pa, "n_plots": raw["n_plots"].get(soil, 0),
                "considered": len(fit), "filtered_out": len(fit) - len(kept),
                "options": [{**c, "exp_margin_per_plot": c["exp_margin_per_acre"] * pa,
                             "p10_per_plot": c["p10_per_acre"] * pa} for c in kept[:top]],
            }
        months.append({"month": mo["month"], "label": mo["label"], "soils": soils})
    out = {k: v for k, v in raw.items() if k != "months_raw"}
    out.update(months=months, max_ploss=max_ploss, top=top)
    return out


def recommend(paths: Paths, store, months: int = 3, irrigation: str = "flood", method: str = "blend",
              max_ploss: float | None = 0.3, top: int = TOP_N, start: date | None = None) -> dict:
    """Cached per inputs + the mtimes of everything the numbers depend on."""
    from farm.web.services import today_ist
    stamp = (_mtime(paths.duckdb), _mtime(paths.config / "crops.yaml"), _mtime(paths.config / "plots.yaml"),
             _mtime(paths.reports / "forecast_latest.parquet"), _mtime(paths.reports / "seasonality_index.csv"),
             today_ist().isoformat())
    key = f"recommend:{months}:{irrigation}:{method}:{start}"
    raw = store._get(key, stamp, lambda: compute(paths, store, months, irrigation, method, start))
    out = shape(raw, max_ploss, top)
    out["cached"] = raw.get("seconds")
    return out


# --------------------------------------------------------------------------
# Needs your attention
# --------------------------------------------------------------------------


def _hours_since(ts: float) -> float | None:
    return (time.time() - ts) / 3600 if ts else None


def update_action(paths: Paths) -> dict:
    """What the single "Update" button should run: a quick refresh (incremental ingest +
    re-model) when the price cache has not been fetched for INGEST_STALE_HOURS, otherwise
    a re-model of the data on disk."""
    from farm.pipeline import read_status
    li = paths.raw / "ceda" / "last_ingest.json"
    last_fetch = _mtime(li)
    st = read_status(paths) or {}
    ing = next((s for s in st.get("steps") or [] if s.get("step") == "ingest" and s.get("status") == "ok"), None)
    if ing and ing.get("finished_at"):
        try:
            last_fetch = max(last_fetch, datetime.fromisoformat(ing["finished_at"]).timestamp())
        except ValueError:
            pass
    age = _hours_since(last_fetch)
    if age is None or age > INGEST_STALE_HOURS:
        why = ("prices have never been fetched from CEDA" if age is None
               else f"prices were last fetched {age / 24:.1f} days ago")
        return {"mode": "quick", "command": "refresh", "args": {"profile": "quick"},
                "label": "Update", "why": f"{why}: a quick ingest fetches what is new, then everything is re-modelled",
                "last_fetch_hours": age}
    return {"mode": "remodel", "command": "refresh", "args": {"skip_ingest": True}, "label": "Update",
            "why": f"prices were fetched {age:.0f} h ago: re-model the data on disk (no network)",
            "last_fetch_hours": age}


def _cached_advisory(paths: Paths) -> list[dict]:
    """Weather rules on the cached 16-day forecast only (never touches the network)."""
    try:
        from farm.ingest import weather as W
        from farm.ui import helpers as U
        wc = W.load_weather_config(paths.config / "weather_points.yaml")
        farm = wc.by_key[wc.fallback]
        cp = paths.raw / "weather" / f"forecast_{farm.lat:.4f}_{farm.lon:.4f}.json"
        if not cp.exists():
            return []
        fc, _ = W.fetch_forecast(paths, farm.lat, farm.lon, max_age_hours=1e9)
        return [a for a in U.field_advisory(fc) if a.get("level") == "warning"] if len(fc) else []
    except Exception:  # noqa: BLE001 - attention must never fail on weather
        return []


def attention(paths: Paths, store, jobs=None) -> dict:
    """[{key, level (critical|warn|info), title, detail, action?, link?}] in priority order."""
    from farm.pipeline import STALE_DAYS, data_status, read_status
    from farm.web.services import today_ist
    items: list[dict[str, Any]] = []
    ds = data_status(paths)
    src = ds.get("data_source")
    upd = update_action(paths)
    if not ds.get("db_exists"):
        items.append({"key": "no_data", "level": "critical", "title": "No price database yet",
                      "detail": "Generate synthetic data to try the app offline, or run a quick ingest for real prices.",
                      "action": {"command": "dev-synth", "label": "Generate synthetic data"}})
    elif src in ("synthetic", "mixed"):
        items.append({"key": "synthetic", "level": "critical", "title": "The model is running on SYNTHETIC prices",
                      "detail": "Every number on this page is a demonstration. Run a quick CEDA ingest (needs network) "
                                "or upload Agmarknet exports to switch to real mandi prices.",
                      "action": {"command": "ingest", "args": {"source": "ceda", "profile": "quick"},
                                 "label": "Run quick ingest", "confirm": "ingest-quick"},
                      "link": {"to": "/data#upload", "label": "Upload CSVs"}})
    latest = ds.get("latest_date")
    if latest:
        gap = (today_ist() - date.fromisoformat(latest[:10])).days
        if src == "real" and gap > 60:
            items.append({"key": "stale", "level": "warn" if gap <= STALE_DAYS else "critical",
                          "title": f"Newest price is {gap} days old",
                          "detail": "CEDA lags about 13 months. Export recent months from Agmarknet 2.0 and upload "
                                    "them to close the gap.",
                          "link": {"to": "/data#upload", "label": "Upload recent CSVs"}})
    if upd["mode"] == "quick" and ds.get("db_exists") and src == "real":
        items.append({"key": "fetch", "level": "info", "title": "New prices may be available",
                      "detail": upd["why"] + ".", "action": {"command": upd["command"], "args": upd["args"],
                                                             "label": "Update", "confirm": "update"}})
    # placeholder costs for crops in the current plan
    pc = paths.reports / "plan.csv"
    if pc.exists():
        try:
            plan = pd.read_csv(pc)
            cfg = store.crops()
            crops = sorted(set(plan["crop"].astype(str)))
            ph = [c for c in crops if c in cfg.crops and _placeholder_costs(cfg.crops[c])]
            if ph:
                names = [cfg.crops[c].display_name.split(" (")[0] for c in ph]
                items.append({"key": "placeholder_costs", "level": "warn",
                              "title": f"{len(ph)} of {len(crops)} crops in the plan use placeholder costs",
                              "detail": "Costs are order-of-magnitude guesses for: " + ", ".join(names[:8])
                                        + (f" and {len(names) - 8} more" if len(names) > 8 else "")
                                        + ". Enter your own cost per acre so the margins mean something.",
                              "crops": ph, "link": {"to": f"/crops?crop={ph[0]}", "label": "Edit costs"}})
        except Exception:  # noqa: BLE001
            pass
    elif ds.get("db_exists"):
        items.append({"key": "no_plan", "level": "warn", "title": "No planting plan yet",
                      "detail": "Run the optimiser to get a 12-month calendar for every plot.",
                      "action": {"command": "simulate", "label": "Run optimiser"}})
    # failed refresh / jobs
    st = read_status(paths)
    if st and not st.get("ok"):
        bad = [s["step"] for s in st.get("steps") or [] if s.get("status") == "error"]
        items.append({"key": "refresh_failed", "level": "critical", "title": "The last refresh failed",
                      "detail": f"Failed step: {', '.join(bad) or 'unknown'}. See Data > Last refresh for the error.",
                      "action": {"command": "refresh", "args": {"skip_ingest": True}, "label": "Re-model only"},
                      "link": {"to": "/data#last-refresh", "label": "See the error"}})
    if jobs is not None:
        recent = [j for j in jobs.list()][:5]
        failed = [j for j in recent if j.status == "error"]
        if failed:
            j = failed[0]
            items.append({"key": "job_failed", "level": "warn", "title": f"Job `{j.command}` failed",
                          "detail": (j.error or "see its log")[:240], "job": j.id,
                          "link": {"to": f"/jobs?job={j.id}", "label": "Open the log"}})
    li = paths.raw / "ceda" / "last_ingest.json"
    if li.exists():
        try:
            d = json.loads(li.read_text())
            if d.get("interrupted"):
                items.append({"key": "ingest_interrupted", "level": "warn", "title": "The last CEDA ingest was interrupted",
                              "detail": "The cache is consistent; running it again resumes where it stopped.",
                              "action": {"command": "ingest", "args": {"source": "ceda", "profile": "quick"},
                                         "label": "Resume ingest", "confirm": "ingest-quick"}})
        except ValueError:
            pass
    for a in _cached_advisory(paths):
        items.append({"key": f"weather_{a.get('rule')}", "level": "warn", "title": "Weather: " + {
            "heavy_rain": "heavy rain ahead", "dry_spell": "long dry spell", "heat": "heat stress"}.get(
            a.get("rule"), str(a.get("rule"))), "detail": a.get("message"), "link": {"to": "/weather", "label": "Weather"}})
    order = {"critical": 0, "warn": 1, "info": 2}
    items.sort(key=lambda x: order.get(x["level"], 3))
    return {"items": items, "update": upd, "today": today_ist().isoformat()}
