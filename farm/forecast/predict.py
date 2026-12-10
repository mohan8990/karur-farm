"""`farm forecast`: q10/q50/q90 price for every crop x scope x horizon from the latest
origin, with the model chosen by the backtest and a loud STALENESS label.

Two kinds of rows (column ``kind``):

* ``from_origin`` - horizons 1..9 months after the origin (the last month with data, or
  ``--origin``). This is what the backtest measured. With CEDA's ~13-month lag most of
  these target months are already in the past (``target_in_past``): they are "nowcasts"
  of months nobody has published yet.
* ``from_today``  - the next 9 calendar months after today. Their effective horizon from
  the origin is ``lag + k`` months; where that exceeds the max backtested horizon (9) the
  row uses climatology and is labelled ``beyond tested range — climatology only``.

A crop whose first month after today is already beyond the tested range gets that label
as its ``crop_status``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from farm.forecast import BEYOND_LABEL, HORIZONS, LEARNED, MAX_H, MODELS
from farm.forecast.backtest import categories
from farm.forecast.features import (WeatherInputs, attach_seasonal_index, build_rows, numeric_features,
                                    seasonal_index_table)
from farm.forecast.models import QCOLS, make_models

FORECAST_FILE = "forecast_latest.parquet"
SELECTION_FILE = "forecast_selection.json"


def month_start(d) -> pd.Timestamp:
    return pd.Timestamp(d).to_period("M").to_timestamp()


def months_between(a, b) -> int:
    """Whole months from month(a) to month(b)."""
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    return (b.year - a.year) * 12 + (b.month - a.month)


def load_selection(reports: Path) -> dict | None:
    p = reports / SELECTION_FILE
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def selected_model(selection: dict | None, commodity: str, h: int) -> tuple[str, str]:
    if not selection:
        return "climatology", "no backtest has been run (`farm backtest`): climatology"
    c = (selection.get("choices") or {}).get(commodity, {}).get(str(h))
    if not c:
        return "climatology", "commodity not in the backtest: climatology"
    return c["model"], c["reason"]


@dataclass
class ForecastResult:
    table: pd.DataFrame
    origin: pd.Timestamp
    today: date
    lag_months: int
    models_fitted: list


def run_forecast(panel: pd.DataFrame, bench: pd.DataFrame | None, cfg, selection: dict | None,
                 origin: str | pd.Timestamp | None = None, crops: list[str] | None = None,
                 today: date | None = None, max_train_rows: int = 60_000,
                 weather: WeatherInputs | None = None, use_weather: bool | None = None) -> ForecastResult:
    """Fit the needed models on all data up to ``origin`` and forecast.

    The learned models use the feature set the backtest selected them with
    (``selection["config"]["use_weather"]``) unless ``use_weather`` is given."""
    today = today or date.today()
    if panel.empty:
        raise ValueError("no monthly price series - run `farm build-db` first")
    data_last = panel.dropna(subset=["price"])["month"].max()
    origin_ts = month_start(origin) if origin is not None else data_last
    if origin_ts > data_last:
        raise ValueError(f"--origin {origin_ts:%Y-%m} is after the last month with data ({data_last:%Y-%m})")
    p = panel[panel["month"] <= origin_ts]
    lag = months_between(origin_ts, today)
    if use_weather is None:
        use_weather = bool(((selection or {}).get("config") or {}).get("use_weather", True))
    if weather is not None:              # weather known by the origin month only
        weather = WeatherInputs(weather.monthly[weather.monthly["month"] <= origin_ts]
                                if weather.monthly is not None and len(weather.monthly) else weather.monthly,
                                weather.point_for_scope, weather.bench_point, weather.outlook, weather.source)
    rows = build_rows(p, bench, HORIZONS, weather=weather)
    rows = attach_seasonal_index(rows, seasonal_index_table(p))
    # each series forecasts from its own last observed month <= origin
    last = rows.groupby(["commodity", "scope"])["origin"].transform("max")
    fc_rows = rows[rows["origin"] == last].copy()
    # extra horizons for the from_today rows are only needed for climatology
    train = rows[rows["y"].notna() & (rows["target_month"] <= origin_ts)]
    need = {selected_model(selection, c, h)[0] for c in fc_rows["commodity"].unique() for h in HORIZONS}
    need |= {"climatology"}
    need = [m for m in MODELS if m in need]
    models = make_models(need, categories(rows), max_train_rows, features=numeric_features(use_weather))
    preds = {}
    for name, m in models.items():
        if name != "climatology" and len(train) < 200:
            continue
        m.fit(train, p)
        preds[name] = m.predict(fc_rows)
    out = []
    agm = {k: c for k, c in cfg.crops.items() if c.price_source == "agmarknet" and c.commodity}
    if crops:
        agm = {k: c for k, c in agm.items() if k in crops}
    by_commodity: dict[str, list] = {}
    for k, c in agm.items():
        by_commodity.setdefault(c.commodity, []).append(c)
    clim = models["climatology"]
    for r_idx, r in fc_rows.iterrows():
        h = int(r["h"])
        model, reason = selected_model(selection, r["commodity"], h)
        if model not in preds:
            model, reason = "climatology", f"{model} could not be fitted (too little data): climatology"
        q = preds[model].loc[r_idx, QCOLS].to_numpy(dtype=float)
        if np.isnan(q).any() and model != "climatology":
            q = preds["climatology"].loc[r_idx, QCOLS].to_numpy(dtype=float)
            model, reason = "climatology", f"{model} had no prediction for this row: climatology"
        tgt = r["target_month"]
        for crop in by_commodity.get(r["commodity"], []):
            out.append(_row(crop, r, "from_origin", h, tgt, model, reason, q, today, lag))
    # from_today rows: next 9 calendar months after today
    tm0 = month_start(today)
    for (comm, scope), g in fc_rows.groupby(["commodity", "scope"]):
        r = g.iloc[0]
        s_origin = r["origin"]
        for k in range(1, MAX_H + 1):
            tgt = tm0 + pd.DateOffset(months=k)
            eff = months_between(s_origin, tgt)
            if 1 <= eff <= MAX_H:
                rr = g[g["h"] == eff].iloc[0]
                model, reason = selected_model(selection, comm, eff)
                if model not in preds:
                    model = "climatology"
                q = preds[model].loc[rr.name, QCOLS].to_numpy(dtype=float)
                label = ""
            else:
                one = r.copy()
                one["target_month"] = tgt
                q = clim.predict(pd.DataFrame([one]))[QCOLS].to_numpy(dtype=float)[0]
                model, reason, label = "climatology", f"effective horizon {eff} > {MAX_H} months", BEYOND_LABEL
            for crop in by_commodity.get(comm, []):
                row = _row(crop, r, "from_today", eff, tgt, model, reason, q, today, lag)
                row["label"] = label or row["label"]
                out.append(row)
    t = pd.DataFrame(out)
    if not t.empty:
        beyond = lag + 1 > MAX_H
        t["crop_status"] = BEYOND_LABEL if beyond else "within tested range"
    return ForecastResult(t, origin_ts, today, lag, list(preds))


def _row(crop, r, kind: str, h: int, tgt, model: str, reason: str, q: np.ndarray, today: date,
         lag: int) -> dict:
    p0 = float(r["price0"])
    lvl = p0 * np.exp(q)
    floor = crop.floor_for(pd.Timestamp(tgt).date()) if crop.has_floor else float("nan")
    floored = False
    if np.isfinite(floor):
        floored = bool((lvl < floor).any())
        lvl = np.maximum(lvl, floor)
    in_past = pd.Timestamp(tgt) <= month_start(today)
    label = "target month already past (not yet in the data)" if in_past else ""
    if h > MAX_H:
        label = BEYOND_LABEL
    return {"crop": crop.key, "commodity": r["commodity"], "scope": r["scope"], "kind": kind,
            "origin": r["origin"], "horizon": int(h), "target_month": pd.Timestamp(tgt),
            "model": model, "reason": reason, "price_at_origin": round(p0, 1),
            "q10": round(float(lvl[0]), 1), "q50": round(float(lvl[1]), 1), "q90": round(float(lvl[2]), 1),
            "price_floor": floor, "floored": floored, "lag_months": lag,
            "months_ahead_of_today": months_between(today, tgt), "target_in_past": bool(in_past),
            "label": label}


def staleness_text(res: ForecastResult) -> str:
    beyond = res.lag_months + 1 > MAX_H
    s = (f"STALENESS: forecast origin {res.origin:%Y-%m} (last month with data); today {res.today:%Y-%m-%d}; "
         f"the data is {res.lag_months} months old. Horizons 1-{MAX_H} from the origin end in "
         f"{(res.origin + pd.DateOffset(months=MAX_H)):%Y-%m}.")
    if beyond:
        s += (f" Every month after today is more than {MAX_H} months past the origin: "
              f"{BEYOND_LABEL.upper()}. Load recent Agmarknet CSVs (`farm ingest --from-csv`) to "
              "bring the origin forward.")
    return s


def write_forecast(res: ForecastResult, reports: Path, synthetic: bool = False) -> list[Path]:
    from farm.analysis.report import md_table
    reports.mkdir(parents=True, exist_ok=True)
    pq = reports / FORECAST_FILE
    t = res.table.copy()
    t.to_parquet(pq, index=False)
    lines = ["# Price forecast (latest)\n"]
    if synthetic:
        lines.append("> **SYNTHETIC DATA** - illustrates the method only.\n")
    lines.append(f"> **{staleness_text(res)}**\n")
    lines.append(f"Generated {datetime.now():%Y-%m-%d %H:%M}. Models fitted: {', '.join(res.models_fitted)}. "
                 "Model per commodity x horizon comes from `reports/forecast_selection.json` (backtest). "
                 "Prices are modal Rs/quintal; quantiles q10/q50/q90; floors (MSP/FRP) applied where "
                 "configured. Scope `local` = the market basket the planner uses.\n")
    if t.empty:
        lines.append("_No forecast rows._\n")
    else:
        for crop, g in t[(t["scope"] == "local") & (t["kind"] == "from_origin")].groupby("crop", sort=True):
            lines.append(f"### {crop} ({g['crop_status'].iat[0]})\n")
            v = g.sort_values("horizon")[["horizon", "target_month", "model", "q10", "q50", "q90", "label"]].copy()
            v["target_month"] = v["target_month"].dt.strftime("%Y-%m")
            lines.append(md_table(v))
    md = reports / "forecast_latest.md"
    md.write_text("\n".join(lines), encoding="utf-8")
    return [pq, md]


def load_forecast(reports: Path) -> pd.DataFrame:
    p = reports / FORECAST_FILE
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


__all__ = ["run_forecast", "write_forecast", "load_forecast", "load_selection", "staleness_text",
           "months_between", "ForecastResult", "LEARNED"]
