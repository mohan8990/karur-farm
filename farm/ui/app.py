"""Karur farm - local Streamlit UI.  Run with `farm ui` (or `streamlit run farm/ui/app.py`).

Pages: Overview, Crop catalog, Prices, Harvest window, Forecast, Weather, Planting calendar, Plots.
Data helpers live in farm/ui/helpers.py (tested without Streamlit).
"""

from __future__ import annotations

import io
from datetime import date

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from farm.config import SOILS, get_paths
from farm.db import load_prices
from farm.pipeline import RefreshOptions, SimOptions, data_status, read_status, run_refresh
from farm.ui import helpers as U

st.set_page_config(page_title="Karur farm", layout="wide")
PATHS = get_paths()
PALETTE = px.colors.qualitative.Alphabet + px.colors.qualitative.Dark24


def _mtime(p) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


# ------------------------------------------------------------------ cached loaders
@st.cache_resource(show_spinner="Loading prices from DuckDB...")
def _prices(_mt: float):
    return load_prices(PATHS)


@st.cache_resource
def _config(_mt: tuple):
    return U.load_config(PATHS)


@st.cache_data
def _season_idx(_mt: float) -> pd.DataFrame:
    p = PATHS.reports / "seasonality_index.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


@st.cache_data(ttl=3 * 3600, show_spinner="Fetching the 16-day forecast from Open-Meteo...")
def _forecast(lat: float, lon: float, _bucket: int):
    from farm.ingest import weather as W
    return W.fetch_forecast(PATHS, lat, lon, max_age_hours=3.0)


@st.cache_data
def _weather_history(_mt: tuple):
    from farm.ingest import weather as W
    monthly, src = W.load_monthly(PATHS)
    wc = W.load_weather_config(PATHS.config / "weather_points.yaml")
    daily, _ = W.load_daily(PATHS, wc.fallback)
    return monthly, daily, src, wc.fallback


def weather_history():
    from farm.ingest.weather import weather_dir
    return _weather_history((_mtime(weather_dir(PATHS) / "monthly.parquet"),
                             _mtime(weather_dir(PATHS, True) / "monthly.parquet")))


def prices():
    if not PATHS.duckdb.exists():
        st.warning("No database yet. Run `farm dev-synth` and then a refresh (Overview page).")
        st.stop()
    return _prices(_mtime(PATHS.duckdb))


def config():
    c = PATHS.config
    return _config((_mtime(c / "crops.yaml"), _mtime(c / "plots.yaml"), _mtime(c / "markets.yaml")))


def rs(x) -> str:
    return "-" if x is None or not np.isfinite(x) else f"Rs {x:,.0f}"


def synthetic_banner(status: dict) -> None:
    level, text = U.data_banner(status)
    if level == "synthetic":
        st.markdown(f"<div style='background:#c62828;color:white;padding:14px 18px;border-radius:6px;"
                    f"font-size:1.25rem;font-weight:700'>SYNTHETIC DATA<br>"
                    f"<span style='font-size:0.95rem;font-weight:500'>{text}</span></div>",
                    unsafe_allow_html=True)
    elif level == "error":
        st.error(text)
    else:
        st.success(text)


def gantt(plan: pd.DataFrame, labour: pd.DataFrame | None, cap: float | None, title: str):
    gf = U.gantt_frame(plan)
    if gf.empty:
        st.info("No plantings.")
        return
    crops = sorted(gf["crop"].unique())
    cmap = {c: PALETTE[i % len(PALETTE)] for i, c in enumerate(crops)}
    fig = px.timeline(gf, x_start="start", x_end="end", y="plot", color="crop", pattern_shape="phase",
                      pattern_shape_map={"growing": "/", "harvest": ""}, color_discrete_map=cmap,
                      hover_data={"exp_margin": ":,.0f", "phase": True}, title=title,
                      category_orders={"plot": sorted(gf["plot"].unique())})
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_layout(height=max(420, 22 * gf["plot"].nunique() + 120), legend_title_text="crop / phase",
                      margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(fig, width="stretch")
    if labour is not None and not labour.empty:
        lf = px.line(labour, x="date", y="acres", title="Labour load: acres planted or harvesting "
                                                        "in the 14-day window starting each day")
        if cap is not None:
            lf.add_hline(y=cap, line_dash="dash", line_color="#c62828", annotation_text=f"cap {cap}")
        lf.update_layout(height=260, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(lf, width="stretch")


def metric_row(m: dict) -> None:
    c = st.columns(4)
    c[0].metric("Expected margin", rs(m.get("expected_margin")))
    c[1].metric("p10 margin (1-in-10 bad year)", rs(m.get("p10_margin")))
    c[2].metric("P(loss)", f"{m.get('prob_loss', float('nan')):.1%}")
    c[3].metric("Max drawdown (mean)", rs(m.get("max_drawdown_mean")))


# ------------------------------------------------------------------ pages
def page_overview() -> None:
    st.title("Karur farm - overview")
    ds = data_status(PATHS)
    synthetic_banner(ds)
    monthly, daily, wsrc, pt = weather_history()
    st.markdown("**Rain:** " + U.season_line(U.season_anomaly(daily, monthly, pt), wsrc)
                + " Details on the Weather page.")

    st.subheader("Refresh")
    st.caption("Same code as `farm refresh`. The quick ingest needs network access to "
               "agmarknet.ceda.ashoka.edu.in; without it the step fails fast and the model is "
               "rebuilt from the data on disk.")
    b1, b2, _ = st.columns([1, 1, 2])
    which = None
    if b1.button("Run refresh (skip ingest)", type="primary"):
        which = RefreshOptions(skip_ingest=True)
    if b2.button("Run refresh (quick ingest)"):
        which = RefreshOptions(profile="quick")
    if which is not None:
        lines: list[str] = []
        with st.spinner("Running refresh... (about a minute on the synthetic data)"):
            st_ = run_refresh(PATHS, which, log=lines.append, confirm=None)
        st.cache_resource.clear()
        st.cache_data.clear()
        (st.success if st_["ok"] else st.error)(f"Refresh {'finished' if st_['ok'] else 'FAILED'} "
                                                f"in {st_['seconds']:.0f}s")
        st.code("\n".join(lines), language=None)

    status = read_status(PATHS)
    if status:
        st.markdown(f"**Last refresh:** {status['started_at']} -> {status['finished_at']} "
                    f"({status['seconds']:.0f}s), **{'OK' if status['ok'] else 'FAILED'}**; "
                    f"data source **{status.get('data_source')}**, latest data date "
                    f"**{status.get('latest_data_date')}**")
        steps = pd.DataFrame([{"step": s["step"], "status": s["status"], "seconds": s.get("seconds"),
                               "finished_at": s.get("finished_at"),
                               "note": s.get("error") or s.get("reason") or ""}
                              for s in status["steps"]])
        st.dataframe(steps, hide_index=True, width="stretch")
        for w in status.get("warnings", []):
            st.warning(w)
    else:
        st.info("No reports/refresh_status.json yet - run a refresh.")

    st.subheader("Recommended planting calendar")
    plan, summ = U.load_plan(PATHS)
    if plan.empty:
        st.info("No plan yet (reports/plan.csv).")
        return
    m = summ.get("metrics", {})
    metric_row(m)
    prm = summ.get("params", {})
    st.caption(f"Horizon {prm.get('start')} + {prm.get('horizon_days')} days; {m.get('n_plantings')} "
               f"plantings on {m.get('planted_acres', 0):.1f} acre-plantings; max share "
               f"{prm.get('max_share')}, labour cap {prm.get('labour_cap_acres')}, multi-year "
               f"{'on' if prm.get('include_multi_year') else 'off'}.")
    mix = U.crop_mix(plan)
    c1, c2 = st.columns(2)
    c1.plotly_chart(px.pie(mix, names="crop", values="acres", title="Crop mix (acres planted)", hole=0.4),
                    width="stretch")
    c2.plotly_chart(px.bar(mix, x="exp_margin", y="crop", orientation="h", title="Expected margin by crop (Rs)")
                    .update_yaxes(autorange="reversed"), width="stretch")


def page_catalog() -> None:
    st.title("Crop catalog")
    cfg, _, _ = config()
    cat = U.catalog_table(cfg)
    f = st.columns(6)
    flt = dict(
        tier=f[0].multiselect("Tier", sorted(cat["tier"].unique())),
        category=f[1].multiselect("Category", sorted(cat["category"].unique())),
        multi_year=f[2].multiselect("Multi-year", [True, False]),
        price_source=f[3].multiselect("Price source", sorted(cat["price_source"].unique())),
        water=f[4].multiselect("Water", ["low", "med", "high"]),
        labour=f[5].multiselect("Labour", ["low", "med", "high"]),
    )
    g = st.columns(3)
    flt["soil"] = g[0].multiselect("Soil", list(SOILS))
    flt["market_channel"] = g[1].multiselect(
        "Market channel", sorted({m for s in cat["market_channel"] for m in s.split(", ")}))
    text = g[2].text_input("Search (English, Tamil, transliteration or alias, e.g. senganthal, nel)")
    view = U.search_crops(U.filter_catalog(cat, **flt), text)
    st.caption(f"{len(view)} of {len(cat)} crops. Select a row to see its full entry.")
    ev = st.dataframe(view, hide_index=True, width="stretch", on_select="rerun",
                      selection_mode="single-row", key="catalog_table")
    rows = ev.selection.rows if ev is not None and hasattr(ev, "selection") else []
    keys = view["crop"].tolist()
    default = keys[rows[0]] if rows else (keys[0] if keys else None)
    if not keys:
        return
    labels = U.crop_options(cfg)
    key = st.selectbox("Crop", keys, index=keys.index(default), format_func=labels.get)
    crop = cfg.crops[key]
    st.subheader(f"{crop.display_name} ({crop.tamil_name}) - tier {crop.tier}")
    if crop.tier_reason:
        st.caption(crop.tier_reason)
    c1, c2 = st.columns([3, 2])
    c1.markdown("**crops.yaml entry**")
    c1.code(U.crop_yaml_text(U.raw_crop_entry(PATHS, key)), language="yaml")
    c2.markdown("**Sourced vs placeholder** (fields without a `sources:` URL are PLACEHOLDERS)")
    c2.dataframe(U.sources_table(crop), hide_index=True, width="stretch",
                 column_config={"source": st.column_config.LinkColumn("source")})
    c2.metric("Breakeven modal price (flood)", f"{crop.breakeven_modal('flood'):,.0f} {crop.price_unit}")


def page_prices() -> None:
    st.title("Prices")
    data = prices()
    if data.is_synthetic:
        st.error("SYNTHETIC DATA - not real mandi prices.")
    cfg, _, _ = config()
    df = data.df
    labels = U.crop_options(cfg)       # EVERY crop in crops.yaml, searchable by any name
    keys = list(labels)
    c = st.columns([2, 2, 1])
    sel_crops = c[0].multiselect("Crop (type English, Tamil or an alias)", keys,
                                 default=[k for k in ("small_onion",) if k in keys] or keys[:1],
                                 format_func=labels.get)
    monthly_all = U.load_monthly_long(PATHS)
    views = [U.crop_price_view(cfg, df, PATHS, k, monthly_all) for k in sel_crops]
    sel = sorted({v.commodity for v in views if v.kind == "mandi"})
    dists = sorted(df.loc[df["commodity"].isin(sel), "district"].dropna().unique())
    dsel = c[1].multiselect("District", dists, default=[d for d in ("Dindigul", "Karur") if d in dists])
    monthly_long = monthly_all[monthly_all["commodity"].isin(sel)] if not monthly_all.empty else monthly_all
    freqs = ["daily", "monthly"] + (["monthly long history (state)"] if not monthly_long.empty else [])
    freq = c[2].radio("Frequency", freqs, index=1)
    if not sel_crops:
        st.info("Pick at least one crop.")
        return
    for v in views:                       # crops without a usable mandi series: say so, show what exists
        if v.kind == "mandi":
            continue
        crop = cfg.crops[v.crop]
        st.subheader(labels[v.crop])
        if v.kind == "mandi_no_rows":
            st.info(v.note)
            if v.table is not None:
                t = v.table.groupby("month", as_index=False)["modal_price"].median()
                f = px.line(t, x="month", y="modal_price", title=f"{v.commodity}: state-level monthly "
                                                                   "modal price (Rs/quintal)")
                if crop.has_floor:
                    f.add_hline(y=crop.floor_for(), line_dash="dash", line_color="#c62828",
                                annotation_text="price floor")
                f.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
                st.plotly_chart(f, width="stretch")
        elif v.kind == "manual":
            st.info(v.note)
            t = v.table
            f = go.Figure()
            f.add_trace(go.Scatter(x=t["year"], y=t["price_rs_per_kg"], mode="lines+markers",
                                   line_shape="hv", name="Rs/kg"))
            f.add_trace(go.Scatter(x=t["year"], y=t["price_rs_per_quintal"], mode="lines+markers",
                                   line_shape="hv", name="Rs/quintal", yaxis="y2", line=dict(dash="dot")))
            f.update_layout(title="Annual price (step = one value per year)", height=340,
                            yaxis=dict(title="Rs/kg"), yaxis2=dict(title="Rs/quintal", overlaying="y",
                                                                   side="right"),
                            margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(f, width="stretch")
            st.dataframe(t, hide_index=True, width="stretch",
                         column_config={"source_url": st.column_config.LinkColumn("source")})
        else:
            st.info(v.note)
            st.dataframe(v.table, hide_index=True, width="stretch")
    if not sel:
        return
    st.subheader("Mandi series: " + ", ".join(sel))
    if freq.startswith("monthly long"):
        s = monthly_long.rename(columns={"month": "date"})
        s["series"] = s["commodity"] + " @ " + s["state"]
        s = s.groupby(["series", "date"], as_index=False)[["modal_price", "min_price", "max_price",
                                                            "arrivals_tonnes"]].median()
    else:
        s = U.price_series(df, sel, dsel or None, "monthly" if freq == "monthly" else "daily")
    if s.empty:
        st.info("No rows for this selection (try other districts).")
        return
    series = s["series"].unique().tolist()
    fig = go.Figure()
    band = len(series) <= 4
    for i, name in enumerate(series):
        g = s[s["series"] == name]
        col = PALETTE[i % len(PALETTE)]
        if band:
            fig.add_trace(go.Scatter(x=g["date"], y=g["max_price"], line=dict(width=0), showlegend=False,
                                     hoverinfo="skip", legendgroup=name))
            fig.add_trace(go.Scatter(x=g["date"], y=g["min_price"], line=dict(width=0), fill="tonexty",
                                     fillcolor=_alpha(col, 0.18), showlegend=False, hoverinfo="skip",
                                     legendgroup=name))
        fig.add_trace(go.Scatter(x=g["date"], y=g["modal_price"], name=name, line=dict(color=col, width=1.6),
                                 legendgroup=name))
    for v in views:
        crop = cfg.crops[v.crop]
        if v.kind == "mandi" and crop.has_floor:
            fig.add_hline(y=crop.floor_for(), line_dash="dash", line_color="#c62828",
                          annotation_text=f"{v.crop} price floor")
    fig.update_layout(title="Modal price (Rs/quintal)" + (", band = min..max" if band else
                                                          " (band hidden for > 4 series)"),
                      height=420, margin=dict(l=10, r=10, t=40, b=10), hovermode="x unified")
    st.plotly_chart(fig, width="stretch")
    if s["arrivals_tonnes"].notna().any():
        af = px.line(s, x="date", y="arrivals_tonnes", color="series", title="Arrivals (tonnes)",
                     color_discrete_sequence=PALETTE)
        af.update_layout(height=280, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(af, width="stretch")

    c1, c2 = st.columns(2)
    idx = _season_idx(_mtime(PATHS.reports / "seasonality_index.csv"))
    if idx.empty:
        from farm.analysis.seasonality import seasonal_index
        idx = seasonal_index(df[df["commodity"].isin(sel)])
    si = U.seasonal_index_for(idx, df, sel, dsel or None)
    if not si.empty:
        sf = px.line(si, x="month", y="index", color="commodity", markers=True,
                     title="Seasonal index (month median / annual median; median across markets)",
                     hover_data=["n_markets"])
        sf.add_hline(y=1.0, line_dash="dot", line_color="#666")
        sf.update_xaxes(tickvals=list(range(1, 13)),
                        ticktext=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
                                  "Nov", "Dec"])
        sf.update_layout(height=360, margin=dict(l=10, r=10, t=40, b=10))
        c1.plotly_chart(sf, width="stretch")
    c2.markdown("**Year over year** (annual median modal price)")
    yoy = U.yoy_table(s)
    c2.dataframe(yoy.pivot_table(index="year", columns="series", values="median_modal")
                 .join(yoy.pivot_table(index="year", columns="series", values="yoy_pct")
                       .add_suffix(" YoY %")), width="stretch")


def _alpha(hex_or_rgb: str, a: float) -> str:
    h = hex_or_rgb.lstrip("#")
    if len(h) == 6:
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        return f"rgba({r},{g},{b},{a})"
    return hex_or_rgb.replace("rgb(", "rgba(").replace(")", f",{a})")


def page_harvest() -> None:
    st.title("Harvest window")
    data = prices()
    cfg, _, mk = config()
    if data.is_synthetic:
        st.error("SYNTHETIC DATA - not real mandi prices.")
    labels = U.crop_options(cfg)
    keys = list(labels)
    c = st.columns([2, 1, 1, 1])
    key = c[0].selectbox("Crop (type English, Tamil or an alias)", keys,
                         index=keys.index("small_onion") if "small_onion" in keys else 0,
                         format_func=labels.get)
    method = c[3].radio("Price method", ["blend", "empirical", "forecast"], index=0,
                        help="blend = 50/50 backtested forecast + history (only where the harvest month "
                             "is within the tested 9-month horizon); otherwise history only")
    crop0 = cfg.crops[key]
    first = min(crop0.planting_months)
    plant = c[1].date_input("Planting date", value=date(date.today().year + 1, first, 1))
    irr = c[2].radio("Irrigation", ["flood", "drip"], horizontal=True)
    if plant.month not in crop0.planting_months:
        st.warning(f"{plant:%B} is not in this crop's planting months {sorted(crop0.planting_months)}.")

    unit = "nos" if crop0.unit_kind == "count" else "quintals"
    st.sidebar.markdown("### Override (this page only)")
    y_def = float(crop0.yield_units(irr))
    cost_label = "Recurring cost Rs/acre/yr" if crop0.multi_year else "Cost Rs/acre per planting"
    y = st.sidebar.number_input(f"Yield ({unit}/acre{'/yr' if crop0.multi_year else ''}, {irr})",
                                min_value=0.0, value=y_def, step=max(1.0, round(y_def / 20, 0)),
                                key=f"y_{key}_{irr}")
    cst = st.sidebar.number_input(cost_label, min_value=0.0, value=float(crop0.total_cost_per_acre),
                                  step=1000.0, key=f"c_{key}")
    if crop0.multi_year:
        st.sidebar.caption(f"Establishment cost {crop0.establishment_cost:,.0f} Rs/acre (unchanged).")
    from farm.pipeline import load_forecast_source
    v = U.harvest_view(data.df, cfg, mk, key, plant, irr, yield_units=y, cost=cst, method=method,
                       forecast=load_forecast_source(PATHS, method))
    d = v.dist
    if not len(v.prices):
        st.info("No harvest-window prices for this crop/date (no mandi series at the local markets?).")
        return
    st.caption(f"Price source **{crop0.price_source}**; harvest window {d.harvest_from} - {d.harvest_to}; "
               f"{d.n_years} historical years. Prices are modal {crop0.price_unit}; farm-gate = modal x "
               f"{crop0.farmgate_discount}.")
    st.markdown(f"**Distribution produced by:** `{d.price_model}` (method requested: {method})"
                + (f" · price floor {d.price_floor:,.0f} ({crop0.price_floor_source}; "
                   f"{d.n_floored} historical years lifted)" if np.isfinite(d.price_floor) else ""))
    if d.price_model.startswith(("blend", "forecast")):
        st.caption("The p10/median/p90 below include the forecast; the per-year charts show history.")
    m = st.columns(4)
    m[0].metric("p10 price", f"{d.p10:,.0f}")
    m[1].metric("median price", f"{d.median:,.0f}")
    m[2].metric("p90 price", f"{d.p90:,.0f}")
    m[3].metric("breakeven price", f"{v.breakeven:,.0f}")
    per = "per year of life" if crop0.multi_year else "per planting"
    m = st.columns(4)
    m[0].metric(f"Expected margin / acre ({per})", rs(v.expected_margin))
    m[1].metric(f"Expected margin / {U.PLOT_ACRES} acre plot", rs(v.per_plot))
    m[2].metric("p10 margin / acre", rs(v.p10_margin))
    m[3].metric("P(loss)", f"{v.prob_loss:.0%}")

    hf = U.harvest_frame(v)
    c1, c2 = st.columns([1, 2])
    box = px.box(hf, y="harvest_price", points="all", hover_data=["year_or_scenario"],
                 title="Harvest-window price distribution")
    box.add_hline(y=v.breakeven, line_dash="dash", line_color="#c62828", annotation_text="breakeven")
    box.update_layout(height=380, margin=dict(l=10, r=10, t=40, b=10))
    c1.plotly_chart(box, width="stretch")
    bar = px.bar(hf, x="year_or_scenario", y="harvest_price",
                 color=np.where(hf["below_breakeven"], "below breakeven", "above breakeven"),
                 color_discrete_map={"below breakeven": "#c62828", "above breakeven": "#257de0"},
                 hover_data=["margin_per_acre", "margin_per_plot", "weight"],
                 title="Harvest price by year (or scenario)")
    bar.add_hline(y=v.breakeven, line_dash="dash", line_color="#c62828")
    bar.update_layout(height=380, margin=dict(l=10, r=10, t=40, b=10), legend_title_text="")
    bar.update_xaxes(type="category")
    c2.plotly_chart(bar, width="stretch")
    st.dataframe(hf, hide_index=True, width="stretch")


def page_forecast() -> None:
    st.title("Forecast")
    data = prices()
    cfg, _, _ = config()
    if data.is_synthetic:
        st.error("SYNTHETIC DATA - backtest and forecast illustrate the method only.")
    from farm.forecast.predict import load_forecast, load_selection
    from farm.forecast.series import build_panel
    fc = load_forecast(PATHS.reports)
    sel = load_selection(PATHS.reports)
    mp = PATHS.reports / "forecast_backtest.parquet"
    met = pd.read_parquet(mp) if mp.exists() else pd.DataFrame()
    if fc.empty:
        st.warning("No forecast yet: run `farm backtest` then `farm forecast` (or a refresh).")
        return
    origin = pd.Timestamp(fc["origin"].max())
    lag = int(fc["lag_months"].iat[0])
    status = fc["crop_status"].iat[0]
    txt = (f"STALENESS: forecast origin {origin:%Y-%m} (last month with data), today {date.today():%Y-%m-%d}: "
           f"the data is {lag} months old. Tested horizons 1-9 months from the origin end "
           f"{(origin + pd.DateOffset(months=9)):%Y-%m}.")
    if "beyond" in status:
        st.markdown(f"<div style='background:#b26a00;color:white;padding:12px 16px;border-radius:6px;"
                    f"font-weight:600'>{txt}<br>Every month after today is {status.upper()}. "
                    "Load recent Agmarknet CSVs (`farm ingest --from-csv`) to move the origin forward."
                    "</div>", unsafe_allow_html=True)
    else:
        st.warning(txt)
    labels = U.crop_options(cfg)
    crops = [k for k in labels if k in set(fc["crop"])]
    c = st.columns([2, 1])
    crop = c[0].selectbox("Crop (mandi-priced crops)", crops, format_func=labels.get,
                          index=crops.index("small_onion") if "small_onion" in crops else 0)
    scopes = U.forecast_scopes(fc, crop)
    scope = c[1].selectbox("Scope", scopes, help="local = the market basket the planner uses; "
                                                  "district:<name>; state:TN")
    fan = U.forecast_fan(fc, crop, scope)
    commodity = cfg.crops[crop].commodity
    panel, _ = build_panel(PATHS, data, [commodity])
    hist = panel[(panel["scope"] == scope)].dropna(subset=["price"])
    hist = hist[hist["month"] >= origin - pd.DateOffset(months=36)]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=hist["month"], y=hist["price"], name="history (monthly modal)",
                             line=dict(color="#191919", width=1.8)))
    x = [origin] + fan["target_month"].tolist()
    p0 = float(fan["price_at_origin"].iat[0]) if len(fan) else np.nan
    fig.add_trace(go.Scatter(x=x, y=[p0] + fan["q90"].tolist(), line=dict(width=0), showlegend=False,
                             hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=[p0] + fan["q10"].tolist(), line=dict(width=0), fill="tonexty",
                             fillcolor="rgba(37,125,224,0.22)", name="q10-q90"))
    fig.add_trace(go.Scatter(x=x, y=[p0] + fan["q50"].tolist(), name="median (q50)",
                             line=dict(color="#257de0", width=2, dash="dash"),
                             customdata=np.array([[""]] + [[m] for m in fan["model"]]),
                             hovertemplate="%{x|%Y-%m}: %{y:,.0f} (%{customdata[0]})"))
    fig.add_vline(x=pd.Timestamp(date.today()).to_period("M").to_timestamp(), line_dash="dot",
                  line_color="#c62828")
    fig.add_annotation(x=pd.Timestamp(date.today()), y=1, yref="paper", text="today", showarrow=False,
                       font=dict(color="#c62828"))
    if cfg.crops[crop].has_floor:
        fig.add_hline(y=cfg.crops[crop].floor_for(), line_dash="dash", line_color="#c62828",
                      annotation_text="price floor")
    fig.update_layout(title=f"{labels[crop]} @ {scope}: history and 1-9 month forecast from {origin:%Y-%m} "
                            "(Rs/quintal)", height=440, margin=dict(l=10, r=10, t=50, b=10),
                      hovermode="x unified")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(fan.assign(target_month=fan["target_month"].dt.strftime("%Y-%m"))
                 .drop(columns=["origin", "price_at_origin"]), hide_index=True, width="stretch")
    st.subheader("Backtest for this crop")
    st.caption("Rolling-origin backtest (docs/accuracy.md). MAPE = median-forecast error; coverage = share "
               "of actuals inside q10-q90 (target 0.80); skill = 1 - pinball / seasonal-naive pinball "
               "(> 0 is better). * = model chosen for that horizon (pooled over scopes).")
    pooled = st.toggle("Pool over all scopes (the selection basis)", value=True)
    bt = U.backtest_table(met, sel, commodity, None if pooled else scope)
    if bt.empty:
        st.info("No backtest rows for this crop/scope (too little history, or `farm backtest` not run).")
    else:
        t1, t2, t3 = st.tabs(["skill", "MAPE %", "coverage"])
        t1.dataframe(U.backtest_pivot(bt, "skill"), hide_index=True, width="stretch")
        t2.dataframe(U.backtest_pivot(bt, "mape_pct"), hide_index=True, width="stretch")
        t3.dataframe(U.backtest_pivot(bt, "coverage"), hide_index=True, width="stretch")
    ch = ((sel or {}).get("choices") or {}).get(commodity, {})
    if ch:
        from farm.forecast.backtest import verdict
        st.markdown(f"**Verdict ({commodity}):** {verdict(ch)}")


def page_weather() -> None:
    import time as _time
    st.title("Weather at the farm")
    from farm.ingest import weather as W
    wc = W.load_weather_config(PATHS.config / "weather_points.yaml")
    farm = wc.by_key[wc.fallback]
    st.caption(f"Point {farm.lat:.4f} N, {farm.lon:.4f} E. Forecast: Open-Meteo (best-match models), "
               "fetched when the page opens and cached for 3 hours. History: ERA5 reanalysis via the "
               "Open-Meteo archive (`farm ingest`), ~25 km grid, ~5 days behind.")
    fc, meta = _forecast(farm.lat, farm.lon, int(_time.time() // (3 * 3600)))
    if fc.empty:
        st.warning("No forecast available: Open-Meteo could not be reached and nothing is cached "
                   f"({meta.get('error')}). The page works offline once a forecast has been fetched.")
    else:
        if meta.get("stale"):
            st.warning(f"Offline: showing the cached forecast from {meta['fetched_at']} ({meta.get('error')}).")
        else:
            st.caption(f"Forecast fetched {meta['fetched_at']}" + (" (cached)" if meta.get("from_cache") else ""))
        fig = go.Figure()
        fig.add_trace(go.Bar(x=fc["date"], y=fc["rain_mm"], name="rain (mm)", marker_color="#257de0",
                             customdata=fc[["rain_prob"]].to_numpy(),
                             hovertemplate="%{x|%d %b}: %{y:.1f} mm (prob %{customdata[0]:.0f}%)"))
        fig.add_trace(go.Scatter(x=fc["date"], y=fc["et0"], name="ET0 (mm/day)", mode="lines+markers",
                                 line=dict(color="#2e7d32", dash="dot")))
        fig.add_trace(go.Scatter(x=fc["date"], y=fc["tmax"], name="tmax (deg C)", yaxis="y2",
                                 line=dict(color="#c62828")))
        fig.add_trace(go.Scatter(x=fc["date"], y=fc["tmin"], name="tmin (deg C)", yaxis="y2",
                                 line=dict(color="#ef9a9a")))
        fig.add_hline(y=U.ADVISORY_RULES["heat_tmax"], yref="y2", line_dash="dash", line_color="#c62828",
                      annotation_text=f"{U.ADVISORY_RULES['heat_tmax']:.0f} deg C")
        fig.update_layout(title="Next 16 days", height=420, hovermode="x unified",
                          yaxis=dict(title="mm"), yaxis2=dict(title="deg C", overlaying="y", side="right"),
                          margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h"))
        st.plotly_chart(fig, width="stretch")
        st.subheader("Field advisory (simple rules)")
        st.caption("Rules of thumb from the forecast, not agronomic advice: >= 20 mm in 3 days -> hold "
                   "sowing/spraying; >= 5 dry days with ET0 > 5 mm/day -> irrigation; tmax >= 38 deg C -> "
                   "heat stress at flowering; wind >= 25 km/h -> spray drift. Thresholds: "
                   "farm/ui/helpers.py ADVISORY_RULES.")
        for a in U.field_advisory(fc):
            (st.warning if a["level"] == "warning" else st.info)(a["message"])
        with st.expander("Forecast table"):
            st.dataframe(fc.assign(date=fc["date"].dt.strftime("%a %d %b")), hide_index=True, width="stretch")

    st.subheader("Last 90 days: rain vs normal")
    monthly, daily, wsrc, pt = weather_history()
    if wsrc == "synthetic":
        st.error("SYNTHETIC weather history (`farm dev-synth`) - run `farm ingest` for the real ERA5 record.")
    rv = U.rain_vs_normal(daily, monthly, pt)
    if rv.empty:
        st.info("No weather history on disk: run `farm ingest` (Open-Meteo archive) or `farm dev-synth`.")
        return
    st.markdown(U.season_line(U.season_anomaly(daily, monthly, pt), wsrc))
    tot, nrm = rv["rain_mm"].sum(), rv["normal_mm"].sum()
    c = st.columns(3)
    c[0].metric("Rain, last 90 days", f"{tot:.0f} mm")
    c[1].metric("Normal (1991-2020)", f"{nrm:.0f} mm")
    c[2].metric("Deficit / surplus", f"{tot - nrm:+.0f} mm", f"{(tot / nrm - 1) if nrm else 0:+.0%}")
    hf = go.Figure()
    hf.add_trace(go.Bar(x=rv["date"], y=rv["rain_mm"], name="daily rain", marker_color="#90caf9"))
    hf.add_trace(go.Scatter(x=rv["date"], y=rv["cum_rain"], name="cumulative rain", yaxis="y2",
                            line=dict(color="#257de0", width=2)))
    hf.add_trace(go.Scatter(x=rv["date"], y=rv["cum_normal"], name="cumulative normal", yaxis="y2",
                            line=dict(color="#191919", dash="dash")))
    hf.update_layout(title=f"{rv['date'].min():%d %b %Y} - {rv['date'].max():%d %b %Y} (last day with data)",
                     height=380, hovermode="x unified", yaxis=dict(title="mm/day"),
                     yaxis2=dict(title="cumulative mm", overlaying="y", side="right"),
                     margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h"))
    st.plotly_chart(hf, width="stretch")
    m = monthly[(monthly["point"] == pt)].sort_values("month").tail(24)
    if len(m):
        mf = px.bar(m, x="month", y="rain_anom", color=np.where(m["rain_anom"] >= 0, "above", "below"),
                    color_discrete_map={"above": "#257de0", "below": "#c62828"},
                    title="Monthly rain anomaly, last 24 months: log((rain+1)/(normal+1)); 0 = normal")
        mf.update_layout(height=300, margin=dict(l=10, r=10, t=40, b=10), legend_title_text="")
        st.plotly_chart(mf, width="stretch")


def page_calendar() -> None:
    st.title("Planting calendar")
    data = prices()
    cfg, plots, mk = config()
    if data.is_synthetic:
        st.error("SYNTHETIC DATA - the plan illustrates the method only.")
    plan, summ = U.load_plan(PATHS)
    prm = summ.get("params", {})
    with st.expander("Re-run the optimiser with different constraints", expanded=False):
        with st.form("opt"):
            c = st.columns(4)
            start = c[0].date_input("Horizon start", value=U.default_horizon_start(summ))
            max_share = c[1].slider("Max share per crop", 0.05, 1.0, float(prm.get("max_share", 0.4)), 0.05)
            labour = c[2].number_input("Labour cap (acres / 14 days)", 0.3, 30.0,
                                       float(prm.get("labour_cap_acres", 3.0)), 0.3)
            gap = c[3].number_input("Stagger: min days between same-crop plantings", 0, 120,
                                    int(prm.get("min_gap_days", 14)), 7)
            c = st.columns(4)
            multi = c[0].checkbox("Include multi-year crops", bool(prm.get("include_multi_year", False)))
            risk = c[1].slider("Risk aversion", 0.0, 1.0, float(prm.get("risk_aversion", 0.5)), 0.1)
            restarts = c[2].number_input("Restarts", 1, 100, int(prm.get("restarts", 30)))
            seed = c[3].number_input("Seed", 0, 10_000, int(prm.get("seed", 7)))
            go_ = st.form_submit_button("Run optimiser", type="primary")
        if go_:
            from farm.analysis import simulate as SIM
            opts = SimOptions(start=start, max_share=max_share, labour_cap=labour, min_gap_days=int(gap),
                              include_multi_year=multi, risk_aversion=risk, restarts=int(restarts),
                              seed=int(seed))
            with st.spinner("Optimising..."):
                try:
                    res = SIM.optimise(data.df, cfg, plots, mk, opts.params())
                except ValueError as exc:
                    st.error(str(exc))
                    res = None
            if res is not None:
                st.session_state["plan_run"] = (res, opts)
        if "plan_run" in st.session_state:
            res, opts = st.session_state["plan_run"]
            st.success("Showing the re-run plan below (not saved). Save it to make it the current plan "
                       "in reports/ (the Overview and `farm report` read it).")
            if st.button("Save as current plan (reports/plan.csv, plan_summary.json, calendar.png)"):
                from farm.analysis import simulate as SIM
                SIM.save_result(res, PATHS.reports, data.is_synthetic)
                SIM.plot_calendar(res, opts.params(), PATHS.reports / "calendar.png",
                                  "SYNTHETIC DATA" if data.is_synthetic else "")
                del st.session_state["plan_run"]
                st.rerun()
            if st.button("Discard re-run"):
                del st.session_state["plan_run"]
                st.rerun()

    if "plan_run" in st.session_state:
        res, opts = st.session_state["plan_run"]
        plan, metrics, start, cap, horizon = (res.frame(), res.metrics, opts.params().start,
                                              opts.labour_cap, opts.horizon_days)
        label = "Re-run plan (unsaved)"
    else:
        metrics, start = summ.get("metrics", {}), U.default_horizon_start(summ)
        cap, horizon = prm.get("labour_cap_acres"), int(prm.get("horizon_days", 365))
        label = "Current plan (reports/plan.csv)"
    if plan.empty:
        st.info("No plan yet. Run a refresh or the optimiser above.")
    else:
        st.subheader(label)
        metric_row(metrics)
        gantt(plan, U.labour_series(plan, start, horizon), cap,
              "Plot timeline (hatched = growing, solid = harvest window)")
        st.dataframe(U.plan_table(plan), hide_index=True, width="stretch",
                     column_config={"exp_margin_rs": st.column_config.NumberColumn(format="%d"),
                                    "p10_margin_rs": st.column_config.NumberColumn(format="%d")})
        d1, d2, _ = st.columns([1, 1, 2])
        d1.download_button("Download plan CSV", U.plan_csv_bytes(plan), "plan.csv", "text/csv")
        d2.download_button("Download as --calendar CSV", U.calendar_csv_bytes(plan), "calendar.csv",
                           "text/csv")

    st.subheader("Score your own plan")
    st.caption("Upload a CSV in `farm simulate --calendar` format: columns plot,crop,plant "
               "(see config/example_calendar.csv).")
    up = st.file_uploader("Plan CSV", type=["csv"])
    if up is not None:
        cal = pd.read_csv(io.BytesIO(up.getvalue()))
        errs = U.validate_calendar(cal, cfg, plots)
        if errs:
            for e in errs:
                st.error(e)
            return
        p = SimOptions(start=pd.to_datetime(cal["plant"]).min().date()).params()
        with st.spinner("Scoring..."):
            m, sp = U.score_calendar(data.df, cfg, plots, mk, cal, p)
        metric_row(m)
        gantt(sp, U.labour_series(sp, p.start, p.horizon_days), None, "Uploaded plan")
        st.dataframe(U.plan_table(sp), hide_index=True, width="stretch")


def page_plots() -> None:
    st.title("Plots")
    path = PATHS.config / "plots.yaml"
    df, ws = U.plots_table(path)
    st.caption(f"Edit config/plots.yaml ({len(df)} plots, {df['acres'].sum():.1f} acres). Add or delete "
               "rows with the table controls. Comments between plot lines in the file are not kept.")
    ed = st.data_editor(
        df, num_rows="dynamic", width="stretch", hide_index=True, key="plots_editor",
        column_config={
            "id": st.column_config.TextColumn("id", required=True),
            "acres": st.column_config.NumberColumn("acres", min_value=0.01, step=0.05, format="%.2f"),
            "soil": st.column_config.SelectboxColumn("soil", options=list(SOILS), required=True),
            "water_source": st.column_config.SelectboxColumn("water_source", options=[""] + ws),
            "notes": st.column_config.TextColumn("notes"),
        })
    errs = U.validate_plots(ed, ws)
    for e in errs:
        st.error(e)
    if st.button("Save", type="primary", disabled=bool(errs)):
        U.save_plots(path, ed)
        st.cache_resource.clear()
        st.success(f"Saved {path}. Re-run the optimiser or a refresh to use the new layout.")


PAGES = {"Overview": page_overview, "Crop catalog": page_catalog, "Prices": page_prices,
         "Harvest window": page_harvest, "Forecast": page_forecast, "Weather": page_weather,
         "Planting calendar": page_calendar,
         "Plots": page_plots}
choice = st.sidebar.radio("Page", list(PAGES))
PAGES[choice]()
