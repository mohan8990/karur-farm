"""Render reports/latest.md from the DuckDB data and the saved plan."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from farm.analysis import harvest_dist, seasonality
from farm.analysis.common import local_markets
from farm.config import CropConfig, Market, Paths
from farm.db import SYNTH_BANNER, PriceData


def md_table(df: pd.DataFrame, floatfmt: str | None = None) -> str:
    """Minimal markdown table (avoids a tabulate dependency)."""
    if df.empty:
        return "_(no rows)_\n"
    cols = list(df.columns)

    def fmt(v) -> str:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return "-"
        if isinstance(v, (float, np.floating)):
            if floatfmt:
                return floatfmt.format(v)
            return f"{v:,.0f}" if abs(v) >= 100 else f"{v:.2f}"
        if isinstance(v, (int, np.integer)) and abs(v) >= 10000:
            return f"{v:,}"
        return str(v)

    lines = ["| " + " | ".join(str(c) for c in cols) + " |",
             "| " + " | ".join("---" for _ in cols) + " |"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(fmt(v) for v in row) + " |")
    return "\n".join(lines) + "\n"


def rs(x: float) -> str:
    return "-" if x is None or not np.isfinite(x) else f"Rs {x:,.0f}"


def coverage(data: PriceData) -> pd.DataFrame:
    df = data.df
    g = df.groupby("commodity").agg(
        varieties=("variety", lambda s: ", ".join(sorted(s.unique())[:3])),
        markets=("market", "nunique"), rows=("modal_price", "size"),
        first=("date", "min"), last=("date", "max"))
    g["first"] = g["first"].dt.strftime("%Y-%m-%d")
    g["last"] = g["last"].dt.strftime("%Y-%m-%d")
    return g.reset_index()


def build_report(
    paths: Paths, data: PriceData, cfg: CropConfig, markets: list[Market],
    plan_csv: Path | None = None, plan_json: Path | None = None,
) -> Path:
    df = data.df
    loc = local_markets(markets)
    synth = data.is_synthetic
    note = "SYNTHETIC DATA" if synth else ""
    out: list[str] = []
    out.append("# Karur farm - crop & planting-calendar report\n")
    if synth:
        out.append(f"> **WARNING: {SYNTH_BANNER}**\n")
    out.append(f"Generated {datetime.now():%Y-%m-%d %H:%M} from `{paths.duckdb.name}`. "
               f"Data sources: **{', '.join(data.sources)}**. "
               f"Price rows: {len(df):,}; {df['date'].min():%Y-%m-%d} to {df['date'].max():%Y-%m-%d}. "
               f"Irrigation assumed: **{cfg.irrigation}**.\n")

    # ---------------- assumptions
    out.append("## Assumptions (read first)\n")
    out.append("""- **Most agronomic and cost numbers in `config/crops.yaml` are PLACEHOLDERS.** Fields with a
  `sources:` URL come from TNAU guides (research-station potentials / state averages), the rest
  are guesses. Every margin below inherits their error. `farm crops --sources` shows which is which.
- Crops without a mandi series are priced from `data/manual/<crop>.csv` (sparse annual farm-gate
  prices + log-normal jitter) or from a `scenarios:` table in crops.yaml.
- Prices are Agmarknet **modal** prices (Rs/quintal) at the configured *local* mandis
  (median across markets per day). Farm-gate realisation = modal x `farmgate_discount`
  (default 0.85) to cover commission, transport and grading.
- "Harvest price" for a planting date = median modal price over the harvest window
  (`plant + duration - harvest_span - pad` to `plant + duration + pad`, pad = """
               + f"{cfg.harvest_window_pad_days}" + """ days)
  in each historical year. Distribution statistics are across years, so with ~10 years
  p10/p90 are coarse.
- History is treated as a sample of possible futures (no trend). A backtested monthly
  forecast is blended in (`--method blend`, the default) ONLY where the harvest month is
  within 9 months of the last month with data and a forecast model beat the baselines;
  with CEDA's ~13-month lag that is usually nowhere - see "Forecasting" below. No leading
  indicators yet. Cobweb effects are not modelled beyond what the history contains.
- Yield risk: independent lognormal noise per planting (CV from `farm simulate --yield-cv`).
  No pest/disease/rain-failure tail events, no water-budget constraint (well yield is
  not modelled), no price impact of our own supply.
- Margins are cash margins over listed costs; own land, family labour unpriced unless
  included in `cost_per_acre.labour`.
""")

    # ---------------- recommended calendar
    out.append("## Recommended planting calendar\n")
    if plan_csv and plan_csv.exists() and plan_json and plan_json.exists():
        plan = pd.read_csv(plan_csv, parse_dates=["plant", "harvest_from", "harvest_to"])
        meta = json.loads(plan_json.read_text())
        m, prm = meta["metrics"], meta["params"]
        if synth or meta.get("synthetic_data"):
            out.append("> Computed from **SYNTHETIC** prices - illustrates the method only.\n")
        out.append(
            f"Horizon: {prm['start']} + {prm['horizon_days']} days. Constraints: soil compatibility, "
            f"max {prm['max_share']:.0%} of land-time per crop, >= {prm['min_gap_days']} days between "
            f"same-crop planting dates (<= {prm['max_plots_per_batch']} plots per date), labour cap "
            f"{prm['labour_cap_acres']} acres planted-or-harvesting per 14-day window, "
            f"risk aversion {prm['risk_aversion']} in the greedy score, {m['restarts']} restarts.\n")
        out.append(md_table(pd.DataFrame([
            {"metric": "Expected total margin", "value": rs(m["expected_margin"])},
            {"metric": "p10 margin (1-in-10 bad year)", "value": rs(m["p10_margin"])},
            {"metric": "p90 margin", "value": rs(m["p90_margin"])},
            {"metric": "Probability of overall loss", "value": f"{m['prob_loss']:.1%}"},
            {"metric": "Max cash drawdown (mean / p90)",
             "value": f"{rs(m['max_drawdown_mean'])} / {rs(m['max_drawdown_p90'])}"},
            {"metric": "Peak working capital (mean)", "value": rs(m["peak_working_capital_mean"])},
            {"metric": "Plantings / planted acre-cycles",
             "value": f"{m['n_plantings']} / {m['planted_acres']:.1f}"},
            {"metric": "Meets p10 floor", "value": str(m.get("meets_min_p10"))},
        ] + ([
            {"metric": "Multi-year plantings / acres",
             "value": f"{m['multi_year_plantings']} / {m['multi_year_acres']:.1f}"},
            {"metric": "Expected margin: sub-annual / multi-year (whole life)",
             "value": f"{rs(m['expected_margin_sub_annual'])} / {rs(m['expected_margin_multi_year_life'])}"},
            {"metric": "Annual-equivalent margin (multi-year life margin / life)",
             "value": rs(m["expected_margin_annual_equivalent"])},
        ] if m.get("multi_year_plantings") else []))))
        if not prm.get("include_multi_year"):
            out.append("\n_Multi-year crops (jasmine, gloriosa, coconut, fruit trees, ...) were "
                       "excluded; rerun `farm simulate --include-multi-year` to let the optimiser "
                       f"use up to {prm.get('max_multi_year_share', 0.2):.0%} of the acreage for them._\n")
        if not plan.empty:
            mix = plan.groupby("crop").agg(plantings=("plot", "size"), acres=("acres", "sum"),
                                           exp_margin=("exp_margin", "sum"),
                                           p10_margin=("p10_margin", "sum")).reset_index()
            mix = mix.sort_values("exp_margin", ascending=False)
            mix["acres"] = mix["acres"].map(lambda x: f"{x:.1f}")
            mix["share_of_acres"] = (plan.groupby("crop")["acres"].sum() / plan["acres"].sum()
                                     ).reindex(mix["crop"]).map(lambda x: f"{x:.0%}").to_numpy()
            for c in ("exp_margin", "p10_margin"):
                mix[c] = mix[c].map(rs)
            out.append("\n**Crop mix** (margins are per-planting stand-alone stats, summed):\n")
            out.append(md_table(mix))
            out.append("\n![calendar](calendar.png)\n")
            by_month = (plan.assign(month=plan["plant"].dt.strftime("%Y-%m"),
                                    pc=plan["plot"] + ":" + plan["crop"])
                        .groupby("month")["pc"].agg(", ".join)
                        .reset_index(name="plantings (plot:crop)"))
            out.append("\n**Plantings by month**\n")
            out.append(md_table(by_month))
            out.append("\n<details><summary>Full calendar (one row per planting)</summary>\n\n")
            tbl = plan.copy()
            for c in ("plant", "harvest_from", "harvest_to"):
                tbl[c] = tbl[c].dt.strftime("%Y-%m-%d")
            out.append(md_table(tbl))
            out.append("\n</details>\n")
    else:
        out.append("_No plan found - run `farm simulate` first._\n")

    # ---------------- forecasting
    out.extend(forecast_section(paths))

    # ---------------- harvest distributions
    out.append("## Price at harvest, by crop and planting month\n")
    out.append("Median modal price (Rs/quintal) in the harvest window across historical years, "
               "with the breakeven modal price implied by placeholder costs & yields. "
               "`exp margin/acre` = yield x median harvest price x farmgate discount - cost (placeholder yields & costs).\n")
    prm_all = (json.loads(plan_json.read_text())["params"] if plan_json and plan_json.exists() else {})
    include_my = bool(prm_all.get("include_multi_year"))
    method = prm_all.get("price_method", "empirical")
    from farm.pipeline import load_forecast_source
    start = None
    if prm_all.get("start"):
        start = datetime.fromisoformat(str(prm_all["start"])[:10]).date()
    hd = harvest_dist.table_all(df, cfg, loc, include_multi_year=include_my, method=method,
                                forecast=load_forecast_source(paths, method), start=start)
    out.append(f"Price method **{method}**; the `price model` column says what actually produced "
               "each row (and why the forecast was not used).\n")
    if not hd.empty:
        crops = cfg.crops
        irr = cfg.irrigation
        hd["exp_margin_per_acre"] = [
            harvest_dist.exp_margin_per_acre(crops[r.crop], r.median, irr) for r in hd.itertuples()]
        hd.to_csv(paths.reports / "harvest_dist.csv", index=False)
        for crop_key, g in hd.groupby("crop", sort=False):
            c = crops[crop_key]
            unit = "nut" if c.unit_kind == "count" else "qtl"
            life = (f"multi-year: {c.crop_life_years:g} y life, first harvest after "
                    f"{c.years_to_first_harvest:g} y; margin is per year of life"
                    if c.multi_year else f"{c.duration_days} d")
            src = {"agmarknet": "mandi series", "manual_annual": f"manual annual series (data/manual/{crop_key}.csv)",
                   "scenario": "scenario table (crops.yaml)"}[c.price_source]
            out.append(f"### {c.display_name}  (`{crop_key}`, {life}; price: {src}; "
                       f"breakeven ~ {rs(c.breakeven_modal(irr))}/{unit})\n")
            t = pd.DataFrame({
                "plant": [f"{datetime(2001, m, 1):%b} {d}" for m, d in zip(g.plant_month, g.plant_day)],
                "harvest window": g.harvest_from + " - " + g.harvest_to,
                "yrs": g["n_years"], "p10": g["p10"], "p25": g["p25"], "median": g["median"],
                "p75": g["p75"], "p90": g["p90"],
                "% yrs < breakeven": (g["frac_below_breakeven"] * 100).round(0).astype("Int64"),
                "exp margin/acre": g["exp_margin_per_acre"],
                "price model": g["price_model"],
            })
            if np.isfinite(g["price_floor"]).any():
                out.append(f"Price floor {rs(float(g['price_floor'].max()))}/{unit} "
                           f"(`{c.price_floor_source}`); historical years lifted to it: "
                           f"{int(g['n_floored'].max())}.\n")
            out.append(md_table(t))
    else:
        out.append("_No harvest-window data for the enabled crops in the local markets._\n")

    # ---------------- seasonality
    out.append("## Seasonality\n")
    idx = seasonality.seasonal_index(df)
    if not idx.empty:
        seasonality.plot_small_multiples(idx, paths.reports / "seasonality.png", note)
        idx.to_csv(paths.reports / "seasonality_index.csv", index=False)
        agg = (idx.groupby(["commodity", "variety", "month"])["index"].median().reset_index()
               .assign(market="(median of markets)"))
        wide = seasonality.wide_table(agg).drop(columns=["market"])
        out.append("Seasonal index = month median / annual median, averaged over years; "
                   "shown here as the median across markets. Per-market values: "
                   "`reports/seasonality_index.csv`.\n")
        out.append("![seasonality](seasonality.png)\n")
        out.append(md_table(wide, floatfmt="{:.2f}"))
        summ = seasonality.summary(df)
        if not summ.empty:
            vol = (summ.groupby(["commodity", "variety"])
                   .agg(markets=("market", "nunique"), median_peak=("peak_month", lambda s: s.mode().iat[0]),
                        median_trough=("trough_month", lambda s: s.mode().iat[0]),
                        peak_to_trough=("peak_to_trough", "median"), yoy_log_std=("yoy_log_std", "median"))
                   .reset_index())
            summ.to_csv(paths.reports / "seasonality_summary.csv", index=False)
            out.append("\n**Peak/trough and year-over-year volatility** (std of log change in annual "
                       "median price; 0.30 ~ +/-30% typical swing):\n")
            out.append(md_table(vol, floatfmt="{:.2f}"))

    # ---------------- data coverage & caveats
    out.append("## Data coverage\n")
    out.append(md_table(coverage(data)))
    out.append("""
## What is UNVERIFIED

- Agmarknet commodity/state IDs (`config/agmarknet_ids.yaml`) - verify with `farm ingest --list-ids`.
- Market name spellings / aliases (`config/markets.yaml`) - check `data/raw/agmarknet/last_ingest.json`
  -> `unmatched_markets_sample` after the first real ingest.
- Agmarknet HTML structure (table id `cphBody_GridPriceData`, column headers) and the
  arrivals endpoint (`Tx_Trend=1`) - the scraper has only been tested on hand-written fixtures.
- Small-onion variety labels (`variety_filter`) and every agronomic/cost placeholder.
""")
    path = paths.reports / "latest.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def forecast_section(paths: Paths) -> list[str]:
    """'## Forecasting' from reports/forecast_selection.json + forecast_latest.parquet."""
    from farm.forecast.backtest import verdict
    from farm.forecast.predict import load_forecast, load_selection
    out = ["## Forecasting\n"]
    sel = load_selection(paths.reports)
    fc = load_forecast(paths.reports)
    plan_js = paths.reports / "plan_summary.json"
    fu = {}
    if plan_js.exists():
        fu = json.loads(plan_js.read_text()).get("metrics", {}).get("forecast_usage", {})
    if not fc.empty:
        o = pd.Timestamp(fc["origin"].max())
        lag = int(fc["lag_months"].iat[0])
        out.append(f"> **STALENESS: forecast origin {o:%Y-%m}, {lag} months before today.** "
                   f"Status: **{fc['crop_status'].iat[0]}**. Horizons 1-9 are counted from the origin, "
                   "so with the CEDA lag the tested horizons mostly cover months that have already "
                   "happened but are not yet published.\n")
    else:
        out.append("_No forecast yet (`farm forecast`)._\n")
    if fu:
        out.append(f"Planner price method: **{fu.get('method')}**; mandi-priced planting options that "
                   f"used the forecast: **{fu.get('options_using_forecast', 0)} of "
                   f"{fu.get('options_checked', 0)}** (the rest fell back to the empirical "
                   "distribution: harvest beyond the 9-month tested range or climatology selected).\n")
    if sel:
        n_f = len(sel.get("folds") or [])
        synth = " on **SYNTHETIC** data" if sel.get("synthetic_data") else ""
        out.append(f"Backtest{synth}: {n_f} rolling-origin folds; selection rule: a learned model must "
                   f"beat seasonal-naive's pinball loss by >= {sel['rules']['margin']:.0%} over >= "
                   f"{sel['rules']['min_origins']} origins. Full tables: `reports/forecast_backtest.md`; "
                   "how to read them: `docs/accuracy.md`.\n")
        rows = []
        for c, ch in sorted(sel.get("choices", {}).items()):
            rows.append({"commodity": c, **{f"h{h}": v["model"].replace("_quantile", "").replace("seasonal_naive", "s-naive")
                                            for h, v in sorted(ch.items(), key=lambda kv: int(kv[0]))},
                         "verdict": verdict(ch)})
        wx = sel.get("weather") or {}
        if wx:
            out.append(f"Weather features ({'used' if wx.get('features_used_for_selection') else 'NOT used'} for "
                       f"model selection; weather data: **{wx.get('source')}**). {wx.get('verdict', '')}"
                       + (" The synthetic weather->price link is INVENTED (farm/ingest/synth.py)."
                          if wx.get("source") == "synthetic" else "")
                       + " Side-by-side table: `reports/forecast_backtest.md` (Weather features).\n")
        out.append("\n<details><summary>Chosen model per commodity and horizon (months)</summary>\n\n")
        out.append(md_table(pd.DataFrame(rows)))
        out.append("\n</details>\n")
    else:
        out.append("_No backtest yet (`farm backtest`); forecasts default to climatology._\n")
    return out
