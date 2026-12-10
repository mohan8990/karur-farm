"""Rolling-origin backtest, metrics and conservative model selection.

Folds: for every year Y from (first year + ``min_train_years``) to the year before the
last year with data, train on everything known by 31 Dec Y (origins <= Y AND targets
<= Dec Y, so no training target is in the future) and forecast every origin month of Y+1
at every horizon 1..9. The seasonal index used as a feature is recomputed from the
training window in each fold.

Rows are compared on a common set: only (series, origin, h) where both baselines
(climatology and seasonal_naive) can predict, so every model is scored on the same rows.

Metrics per (commodity, scope, horizon, model):
* ``mae`` / ``mape`` of the median price (``price_t * exp(q50)`` vs the actual price)
* ``pinball_q10/q50/q90`` on the log-return scale and their mean ``pinball``
* ``coverage`` = share of actuals inside [q10, q90] (target 0.80)
* ``skill`` = 1 - pinball / pinball(seasonal_naive) on the same rows (> 0 = better)
* ``n``, ``n_origins``

Selection per (commodity, horizon), pooled over the commodity's scopes:
1. fewer than ``min_history_months`` (36) months of history -> climatology;
2. no backtest rows -> climatology;
3. otherwise the better baseline (lower pinball of climatology / seasonal_naive), unless a
   learned model (gbm_quantile / ridge) has at least ``min_origins`` distinct backtest
   origin months AND a pinball loss at least ``margin`` (5%) below seasonal_naive's - then
   the best such learned model, if it also beats the better baseline.

Weather comparison (``compare_weather``, default on): in every fold the learned models are
also fitted with the OTHER feature set (without the weather block when ``use_weather``,
with it when ``--no-weather``) on exactly the same rows. Selection uses only the primary
set; the comparison goes to ``reports/forecast_weather_comparison.parquet`` and the
"Weather features" section of ``forecast_backtest.md``.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from farm.forecast import BASELINES, HORIZONS, LEARNED, MODELS
from farm.forecast.features import (WeatherInputs, attach_seasonal_index, build_rows, numeric_features,
                                    seasonal_index_table)
from farm.forecast.models import QCOLS, make_models
from farm.forecast.series import history_months

Log = Callable[[str], None]


@dataclass
class BacktestConfig:
    horizons: tuple = HORIZONS
    models: tuple = MODELS
    min_train_years: int = 4
    max_train_rows: int = 60_000
    max_folds: int | None = None       # keep only the most recent folds (runtime on long histories)
    margin: float = 0.05               # learned model must beat seasonal_naive pinball by this
    min_origins: int = 24              # ... with at least this many distinct backtest origins
    min_history_months: int = 36       # less history -> climatology
    seed: int = 0
    use_weather: bool = True           # weather + outlook features in the learned models
    compare_weather: bool = True       # also fit the learned models with the other feature set


@dataclass
class BacktestResult:
    preds: pd.DataFrame
    metrics: pd.DataFrame
    selection: dict
    folds: list = field(default_factory=list)
    seconds: float = 0.0
    config: BacktestConfig = field(default_factory=BacktestConfig)
    weather_comparison: pd.DataFrame = field(default_factory=pd.DataFrame)
    weather_source: str = "none"
    weather_coverage: float = 0.0      # share of scored rows with a non-NaN rain_anom_3
    weak_ne_seasons: list = field(default_factory=list)   # NE monsoon years < 75% of normal in the data


def pinball(y: np.ndarray, q: np.ndarray, tau: float) -> np.ndarray:
    d = y - q
    return np.maximum(tau * d, (tau - 1) * d)


def categories(rows: pd.DataFrame) -> dict[str, list[str]]:
    return {"commodity": sorted(rows["commodity"].unique()), "scope_kind": sorted(rows["scope_kind"].unique())}


def fit_predict(models: dict, train: pd.DataFrame, test: pd.DataFrame, panel_cut: pd.DataFrame) -> pd.DataFrame:
    """Fit every model on ``train`` and predict ``test``; long frame with a ``model`` column."""
    out = []
    for name, m in models.items():
        m.fit(train, panel_cut)
        p = m.predict(test)
        out.append(test[["commodity", "scope", "origin", "h", "target_month", "lp0", "price0",
                         "y", "price_fut"]].assign(model=name, **{c: p[c].to_numpy() for c in QCOLS}))
    return pd.concat(out, ignore_index=True)


def run_backtest(panel: pd.DataFrame, bench: pd.DataFrame | None = None,
                 cfg: BacktestConfig | None = None, log: Log = lambda m: None,
                 weather: WeatherInputs | None = None) -> BacktestResult:
    cfg = cfg or BacktestConfig()
    t0 = time.monotonic()
    rows = build_rows(panel, bench, cfg.horizons, weather=weather)
    hist = history_months(panel)
    wsrc = weather.source if weather is not None else "none"
    if rows.empty:
        sel = select_models(pd.DataFrame(), hist, cfg)
        return BacktestResult(pd.DataFrame(), pd.DataFrame(), sel, [], time.monotonic() - t0, cfg,
                              weather_source=wsrc)
    have_wx = bool(rows["rain_anom_3"].notna().any() or rows["outlook_cat"].notna().any())
    compare = cfg.compare_weather and have_wx
    feats = numeric_features(cfg.use_weather)
    alt_feats = numeric_features(not cfg.use_weather)
    alt_models = [m for m in cfg.models if m in LEARNED]
    cats = categories(rows)
    years = sorted(rows["origin"].dt.year.unique())
    first, last = years[0], years[-1]
    fold_years = list(range(first + cfg.min_train_years, last))
    if cfg.max_folds:
        fold_years = fold_years[-cfg.max_folds:]
    preds, alt, folds = [], [], []
    for Y in fold_years:
        cutoff = pd.Timestamp(Y, 12, 1)
        panel_cut = panel[panel["month"] <= cutoff]
        si = seasonal_index_table(panel_cut)
        r = attach_seasonal_index(rows, si)
        train = r[(r["origin"] <= cutoff) & (r["target_month"] <= cutoff) & r["y"].notna()]
        test = r[(r["origin"].dt.year == Y + 1) & r["y"].notna()]
        if len(train) < 200 or test.empty:
            log(f"  fold train<= {Y}: skipped (train {len(train)}, test {len(test)} rows)")
            continue
        f0 = time.monotonic()
        models = make_models(cfg.models, cats, cfg.max_train_rows, cfg.seed, features=feats)
        preds.append(fit_predict(models, train, test, panel_cut).assign(fold=Y + 1))
        if compare and alt_models:
            am = make_models(alt_models, cats, cfg.max_train_rows, cfg.seed, features=alt_feats)
            alt.append(fit_predict(am, train, test, panel_cut).assign(fold=Y + 1))
        folds.append({"train_through": Y, "test_year": Y + 1, "train_rows": int(len(train)),
                      "test_rows": int(len(test)), "seconds": round(time.monotonic() - f0, 1)})
        log(f"  fold train<= {Y} -> test {Y + 1}: {len(train):,} train rows, {len(test):,} test rows, "
            f"{folds[-1]['seconds']}s")
    pr = pd.concat(preds, ignore_index=True) if preds else pd.DataFrame()
    pr = common_rows(pr)
    met = metrics(pr)
    sel = select_models(pr, hist, cfg)
    cmp_ = pd.DataFrame()
    if alt and not pr.empty:
        k = ["commodity", "scope", "origin"]
        ne = rows.drop_duplicates(k)[k + ["ne_anom_last"]]
        cmp_ = weather_comparison(pr.merge(ne, on=k, how="left"), pd.concat(alt, ignore_index=True),
                                  cfg.use_weather)
    cov = 0.0
    if not pr.empty:
        k = ["commodity", "scope", "origin"]
        w = rows.drop_duplicates(k).set_index(k)["rain_anom_3"]
        cov = float(w.reindex(pd.MultiIndex.from_frame(pr[k])).notna().mean())
    weak = []
    if "ne_anom_last" in rows:
        o = rows.drop_duplicates(["origin"])[["origin", "ne_anom_last"]].dropna()
        o = o.assign(ne_year=np.where(o["origin"].dt.month == 12, o["origin"].dt.year, o["origin"].dt.year - 1))
        weak = sorted(int(y) for y in o.loc[o["ne_anom_last"] < WEAK_NE, "ne_year"].unique())
    return BacktestResult(pr, met, sel, folds, round(time.monotonic() - t0, 1), cfg,
                          weather_comparison=cmp_, weather_source=wsrc, weather_coverage=round(cov, 3),
                          weak_ne_seasons=weak)


def weather_verdict(res: "BacktestResult", threshold: float = -0.02) -> str:
    """One plain sentence: did the weather block help the GBM anywhere by >= 2%?"""
    c = res.weather_comparison
    if c is None or c.empty:
        return "No weather comparison (no weather data on disk)."
    g = c[(c["model"] == "gbm_quantile") & (c["slice"] == "all") & (c["commodity"] == "ALL")]
    best = g.loc[g["change"].idxmin()] if len(g) else None
    first_test = res.folds[0]["test_year"] if res.folds else None
    # a season Y shows up in prices in Feb-Apr of Y+1, so the first fold (trained through Dec
    # of first_test - 1) has seen seasons Y <= first_test - 2
    seen = [y for y in res.weak_ne_seasons if first_test is None or y <= first_test - 2]
    seasons = (f"{len(res.weak_ne_seasons)} weak NE monsoon season(s) (< 75% of normal) in the weather "
               f"record over the price years ({', '.join(map(str, res.weak_ne_seasons)) or 'none'})")
    if best is not None and best["change"] <= threshold:
        return (f"Weather features helped: pooled GBM pinball {best['change']:+.1%} at h{int(best['horizon'])}. "
                f"Basis: {seasons}.")
    return (f"Weather features did NOT clearly help: best pooled GBM change "
            f"{(best['change'] if best is not None else float('nan')):+.1%} (threshold {threshold:+.0%}). "
            f"Basis: {seasons}; the first fold's training data includes the price response to "
            f"{len(seen)} of them. With this few seasons a tree model may not learn a monsoon -> price "
            "link even when one exists in the data.")


#: "weak NE monsoon" slice of the comparison: last Oct-Dec rain below 75% of normal ...
WEAK_NE = float(np.log(0.75))
#: ... and a target month in Jan-May (the months after the season)
WEAK_NE_TARGET_MONTHS = (1, 2, 3, 4, 5)


def weather_comparison(primary: pd.DataFrame, alt: pd.DataFrame, primary_has_weather: bool) -> pd.DataFrame:
    """Pinball of each learned model with vs without the weather features on the SAME rows
    (the primary run's common rows), per (commodity, horizon) pooled over scopes, plus
    an ``ALL`` commodity row per horizon. ``change`` = with / without - 1 (negative = the
    weather features reduced the loss). ``slice`` = ``all`` (every scored forecast) or
    ``weak_ne`` (only forecasts made after a weak NE monsoon - ``ne_anom_last`` below
    log(0.75) - for a target month in Jan-May: where a NE-monsoon effect would show)."""
    key = ["commodity", "scope", "origin", "h", "model"]
    if "ne_anom_last" not in primary.columns:
        primary = primary.assign(ne_anom_last=np.nan)
    p = primary[primary["model"].isin(LEARNED)]
    a = alt.merge(p[key], on=key, how="inner")
    if a.empty:
        return pd.DataFrame()
    weak = ((p["ne_anom_last"] < WEAK_NE) & p["target_month"].dt.month.isin(WEAK_NE_TARGET_MONTHS))
    sp = pd.concat([p[key], _score(p)[["pinball"]]], axis=1).assign(weak=weak.to_numpy())
    a = a.reset_index(drop=True)
    sa = pd.concat([a[key], _score(a)[["pinball"]]], axis=1)
    sa = sa.merge(sp[key + ["weak"]], on=key, how="left")
    with_, without = (sp, sa) if primary_has_weather else (sa, sp)
    out = []
    for slice_ in ("all", "weak_ne"):
        w0 = with_ if slice_ == "all" else with_[with_["weak"].astype(bool)]
        o0 = without if slice_ == "all" else without[without["weak"].fillna(False).astype(bool)]
        if w0.empty:
            continue
        for by_all in (False, True):
            keys = ["h", "model"] if by_all else ["commodity", "h", "model"]
            w = w0.groupby(keys)["pinball"].agg(["mean", "size"]).rename(
                columns={"mean": "pinball_weather", "size": "n"})
            o = o0.groupby(keys)["pinball"].mean().rename("pinball_no_weather")
            t = w.join(o).reset_index()
            if by_all:
                t.insert(0, "commodity", "ALL")
            out.append(t.assign(slice=slice_))
    r = pd.concat(out, ignore_index=True).rename(columns={"h": "horizon"})
    r["change"] = r["pinball_weather"] / r["pinball_no_weather"] - 1
    return r[["slice", "commodity", "horizon", "model", "n", "pinball_weather", "pinball_no_weather", "change"]]


def common_rows(pr: pd.DataFrame) -> pd.DataFrame:
    """Keep (series, origin, h) rows where both baselines have a prediction; drop model
    rows with NaN quantiles (a learned model always predicts)."""
    if pr.empty:
        return pr
    key = ["commodity", "scope", "origin", "h"]
    ok = pr[pr["model"].isin(BASELINES)].assign(v=lambda d: d["q50"].notna())
    good = ok.groupby(key)["v"].agg(lambda s: bool(s.all()) and len(s) == len(BASELINES))
    good = good[good].index
    pr = pr.set_index(key)
    pr = pr[pr.index.isin(good)].reset_index()
    return pr[pr["q50"].notna()]


def _score(pr: pd.DataFrame) -> pd.DataFrame:
    y = pr["y"].to_numpy()
    s = pd.DataFrame(index=pr.index)
    for c, tau in zip(QCOLS, (0.1, 0.5, 0.9)):
        s[f"pinball_{c}"] = pinball(y, pr[c].to_numpy(), tau)
    s["pinball"] = s[[f"pinball_{c}" for c in QCOLS]].mean(axis=1)
    med = pr["price0"].to_numpy() * np.exp(pr["q50"].to_numpy())
    s["ae"] = np.abs(med - pr["price_fut"].to_numpy())
    s["ape"] = s["ae"] / pr["price_fut"].to_numpy()
    s["cover"] = ((y >= pr["q10"].to_numpy()) & (y <= pr["q90"].to_numpy())).astype(float)
    return s


def metrics(pr: pd.DataFrame, by: tuple = ("commodity", "scope", "h", "model")) -> pd.DataFrame:
    cols = ["commodity", "scope", "horizon", "model", "n", "n_origins", "mae", "mape", "pinball",
            "pinball_q10", "pinball_q50", "pinball_q90", "coverage", "skill"]
    if pr.empty:
        return pd.DataFrame(columns=cols)
    s = pd.concat([pr, _score(pr)], axis=1)
    g = s.groupby(list(by))
    m = g.agg(n=("y", "size"), n_origins=("origin", "nunique"), mae=("ae", "mean"), mape=("ape", "mean"),
              pinball=("pinball", "mean"), pinball_q10=("pinball_q10", "mean"),
              pinball_q50=("pinball_q50", "mean"), pinball_q90=("pinball_q90", "mean"),
              coverage=("cover", "mean")).reset_index()
    keys = [k for k in by if k != "model"]
    sn = m[m["model"] == "seasonal_naive"].set_index(keys)["pinball"]
    m["skill"] = 1 - m["pinball"] / sn.reindex(pd.MultiIndex.from_frame(m[keys]) if len(keys) > 1
                                                else m[keys[0]]).to_numpy()
    m = m.rename(columns={"h": "horizon"})
    return m[[c for c in cols if c in m.columns]]


def select_models(pr: pd.DataFrame, hist: pd.Series, cfg: BacktestConfig) -> dict:
    """{"commodity": {"h": {"model", "reason", "evidence"}}} plus metadata."""
    out: dict = {"generated_at": datetime.now().isoformat(timespec="seconds"),
                 "rules": {"margin": cfg.margin, "min_origins": cfg.min_origins,
                           "min_history_months": cfg.min_history_months,
                           "metric": "mean pinball loss (q10/q50/q90, log return), pooled over scopes"},
                 "choices": {}}
    agg = metrics(pr, by=("commodity", "h", "model")) if not pr.empty else pd.DataFrame()
    commodities = sorted(set(hist.index) | (set(agg["commodity"]) if len(agg) else set()))
    for c in commodities:
        out["choices"][c] = {}
        hm = int(hist.get(c, 0))
        for h in cfg.horizons:
            ev = {}
            if len(agg):
                a = agg[(agg["commodity"] == c) & (agg["horizon"] == h)].set_index("model")
                ev = {m: {"pinball": round(float(a.at[m, "pinball"]), 5),
                          "skill": round(float(a.at[m, "skill"]), 4),
                          "coverage": round(float(a.at[m, "coverage"]), 3),
                          "mape": round(float(a.at[m, "mape"]), 4),
                          "n_origins": int(a.at[m, "n_origins"])} for m in a.index}
            out["choices"][c][str(h)] = choose(ev, hm, cfg)
    return out


def choose(ev: dict, history_months: int, cfg: BacktestConfig) -> dict:
    """The selection rule for one (commodity, horizon). ``ev`` = {model: {pinball, n_origins, ...}}."""
    if history_months < cfg.min_history_months:
        return {"model": "climatology", "reason": f"only {history_months} months of history "
                f"(< {cfg.min_history_months}): climatology", "evidence": ev}
    if "seasonal_naive" not in ev or "climatology" not in ev:
        return {"model": "climatology", "reason": "no backtest evidence: climatology", "evidence": ev}
    base = min(BASELINES, key=lambda m: ev[m]["pinball"])
    sn = ev["seasonal_naive"]["pinball"]
    ok = []
    notes = []
    for m in LEARNED:
        if m not in ev:
            continue
        imp = 1 - ev[m]["pinball"] / sn if sn > 0 else 0.0
        if ev[m]["n_origins"] < cfg.min_origins:
            notes.append(f"{m}: {ev[m]['n_origins']} origins < {cfg.min_origins}")
        elif imp < cfg.margin:
            notes.append(f"{m}: {imp:+.1%} vs seasonal_naive (needs >= {cfg.margin:.0%})")
        else:
            ok.append(m)
    best = min(ok, key=lambda m: ev[m]["pinball"]) if ok else None
    if best and ev[best]["pinball"] < ev[base]["pinball"]:
        imp = 1 - ev[best]["pinball"] / sn
        return {"model": best, "reason": f"{best} beats seasonal_naive by {imp:.1%} over "
                f"{ev[best]['n_origins']} origins", "evidence": ev}
    if best:
        notes.append(f"{best} beats seasonal_naive but not {base}")
    return {"model": base, "reason": f"{base} is the better baseline"
            + (f"; {'; '.join(notes)}" if notes else ""), "evidence": ev}


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

def _runs(hs: list[int]) -> str:
    if not hs:
        return ""
    out, s, p = [], hs[0], hs[0]
    for h in hs[1:] + [None]:
        if h is not None and h == p + 1:
            p = h
            continue
        out.append(f"{s}" if s == p else f"{s}-{p}")
        if h is not None:
            s = p = h
    return ", ".join(out) + (" month" if hs == [1] else " months")


def verdict(choices: dict) -> str:
    """Plain-English verdict for one commodity from its per-horizon choices."""
    by: dict[str, list[int]] = {}
    for h, c in sorted(choices.items(), key=lambda kv: int(kv[0])):
        by.setdefault(c["model"], []).append(int(h))
    first = next(iter(choices.values()))
    if "history" in first["reason"] or "no backtest" in first["reason"]:
        return f"Not enough evidence ({first['reason']}); use climatology at every horizon."
    learned = {m: hs for m, hs in by.items() if m in LEARNED}
    parts = []
    if learned:
        for m, hs in learned.items():
            parts.append(f"{'GBM' if m == 'gbm_quantile' else 'Ridge'} beats seasonal-naive by the margin at "
                         f"{_runs(hs)}")
        lh = sorted(h for hs in learned.values() for h in hs)
        rest = [h for h in range(1, 10) if h not in lh]
        if rest:
            parts[-1] += ", not beyond" if min(rest) > max(lh) else ", not at the others"
    else:
        parts.append("No learned model beats seasonal-naive by the margin at any horizon")
    for m in BASELINES:
        if m in by:
            parts.append(f"use {m.replace('_', '-')} at {_runs(by[m])}")
    return "; ".join(parts) + "."


def write_reports(res: BacktestResult, reports: Path, synthetic: bool = False,
                  commodity_category: dict[str, str] | None = None) -> list[Path]:
    reports.mkdir(parents=True, exist_ok=True)
    pq = reports / "forecast_backtest.parquet"
    res.metrics.to_parquet(pq, index=False)
    js = reports / "forecast_selection.json"
    sel = dict(res.selection)
    sel["synthetic_data"] = synthetic
    sel["folds"] = res.folds
    sel["config"] = {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(res.config).items()}
    sel["seconds"] = res.seconds
    sel["weather"] = {"source": res.weather_source, "coverage": res.weather_coverage,
                      "features_used_for_selection": bool(res.config.use_weather),
                      "weak_ne_seasons": res.weak_ne_seasons, "verdict": weather_verdict(res),
                      "headline": weather_headline(res.weather_comparison, commodity_category)}
    js.write_text(json.dumps(sel, indent=2, default=str), encoding="utf-8")
    md = reports / "forecast_backtest.md"
    md.write_text(backtest_markdown(res, synthetic, commodity_category), encoding="utf-8")
    out = [pq, js, md]
    wc = reports / "forecast_weather_comparison.parquet"
    if not res.weather_comparison.empty:
        res.weather_comparison.to_parquet(wc, index=False)
        out.append(wc)
    else:
        wc.unlink(missing_ok=True)
    return out


def weather_headline(cmp_: pd.DataFrame, commodity_category: dict[str, str] | None = None,
                     model: str = "gbm_quantile", top: int = 5) -> list[str]:
    """Plain sentences: "weather features changed pinball by X% at horizon h for crop c"."""
    if cmp_ is None or cmp_.empty:
        return []
    weak = cmp_[(cmp_["model"] == model) & (cmp_["slice"] == "weak_ne")] if "slice" in cmp_ else cmp_.iloc[:0]
    c = cmp_[(cmp_["model"] == model) & ((cmp_["slice"] == "all") if "slice" in cmp_ else True)]
    if c.empty:
        return []
    out = []
    allr = c[c["commodity"] == "ALL"].set_index("horizon")["change"]
    if len(allr):
        out.append("All commodities pooled: weather features changed GBM pinball by "
                   + ", ".join(f"{v:+.1%} at h{int(h)}" for h, v in allr.items()) + ".")
    per = c[c["commodity"] != "ALL"]
    if commodity_category:
        per = per.assign(cat=per["commodity"].map(commodity_category).fillna("other"))
        for cat, g in per.groupby("cat"):
            agg = (g.assign(pw=g["pinball_weather"] * g["n"], po=g["pinball_no_weather"] * g["n"])
                   .groupby("horizon")[["pw", "po"]].sum())
            w = agg["pw"] / agg["po"] - 1          # n-weighted pooled change per horizon
            best = w.idxmin()
            out.append(f"{cat} ({g['commodity'].nunique()} commodities): best at h{int(best)} "
                       f"({w[best]:+.1%}); range {w.min():+.1%} .. {w.max():+.1%} over h1-h9.")
    if len(weak):
        wa = weak[weak["commodity"] == "ALL"].set_index("horizon")
        if commodity_category:
            wv = weak[weak["commodity"] != "ALL"].assign(cat=lambda d: d["commodity"].map(commodity_category))
            wv = wv[wv["cat"] == "vegetable"]
            if len(wv):
                agg = (wv.assign(pw=wv["pinball_weather"] * wv["n"], po=wv["pinball_no_weather"] * wv["n"])
                       .groupby("horizon")[["pw", "po", "n"]].sum())
                ch = agg["pw"] / agg["po"] - 1
                out.append("After a weak NE monsoon (<75% of normal; target Jan-May), vegetables: "
                           + ", ".join(f"{v:+.1%} at h{int(h)}" for h, v in ch.items())
                           + f" ({int(agg['n'].sum())} forecasts).")
        if len(wa):
            out.append("After a weak NE monsoon, all commodities: "
                       + ", ".join(f"{v:+.1%} at h{int(h)}" for h, v in wa["change"].items()) + ".")
    for _, r in per.nsmallest(top, "change").iterrows():
        out.append(f"weather features changed pinball by {r['change']:+.1%} at horizon {int(r['horizon'])} "
                   f"for crop {r['commodity']} ({int(r['n'])} forecasts)")
    worst = per.nlargest(1, "change")
    for _, r in worst.iterrows():
        out.append(f"largest deterioration: {r['change']:+.1%} at horizon {int(r['horizon'])} for crop "
                   f"{r['commodity']}")
    return out


def headline(res: BacktestResult) -> pd.DataFrame:
    """Winner counts by horizon over commodities (for the summary)."""
    rows = []
    for c, ch in res.selection.get("choices", {}).items():
        for h, v in ch.items():
            rows.append({"commodity": c, "horizon": int(h), "model": v["model"]})
    if not rows:
        return pd.DataFrame()
    d = pd.DataFrame(rows)
    return d.pivot_table(index="model", columns="horizon", values="commodity", aggfunc="count",
                         fill_value=0)


def weather_markdown(res: BacktestResult, synthetic: bool, commodity_category: dict | None) -> list[str]:
    from farm.analysis.report import md_table
    out = ["\n## Weather features: with vs without\n"]
    src = res.weather_source
    if res.weather_comparison is None or res.weather_comparison.empty:
        why = ("no weather data on disk (run `farm ingest` or `farm dev-synth`)" if src == "none"
               else "the comparison was switched off")
        out.append(f"_No comparison: {why}._\n")
        return out
    prim = "WITH" if res.config.use_weather else "WITHOUT"
    out.append(f"The learned models were fitted twice per fold on identical rows: with and without the "
               f"weather block (rain/temperature/ET0 anomalies, last NE/SW monsoon, Nashik rain for onion, "
               f"IMD outlook). Model selection above used the run {prim} weather features "
               f"(`forecast.use_weather`, `farm backtest --no-weather`). Weather data: **{src}**; "
               f"{res.weather_coverage:.0%} of scored forecasts had a rain anomaly available. "
               "`change` = pinball(with) / pinball(without) - 1, so **negative = weather helped**.\n")
    if synthetic or src == "synthetic":
        out.append("> **The weather->price link in this data is INVENTED.** `farm dev-synth` adds a price "
                   "spike to vegetables 2-4 months after a weak synthetic NE monsoon (farm/ingest/synth.py) "
                   "so the pipeline has something to find. A gain here only shows the features are wired "
                   "correctly and the backtest can detect such a link; it says nothing about real markets.\n")
    out.append(f"**Verdict:** {weather_verdict(res)}\n")
    hl = weather_headline(res.weather_comparison, commodity_category)
    if hl:
        out.append("**Headline (GBM):**\n")
        out.extend(f"* {h}" for h in hl)
        out.append("")
    c = res.weather_comparison
    for model, slice_ in (("gbm_quantile", "all"), ("ridge", "all"), ("gbm_quantile", "weak_ne")):
        t = c[(c["model"] == model) & (c["slice"] == slice_)]
        if t.empty:
            continue
        pv = t.pivot_table(index="commodity", columns="horizon", values="change")
        pv = pv.loc[["ALL"] + sorted(i for i in pv.index if i != "ALL")]
        tbl = pd.DataFrame({"commodity": pv.index})
        if commodity_category:
            tbl["category"] = [commodity_category.get(i, "") for i in pv.index]
        for h in pv.columns:
            tbl[f"h{int(h)}"] = [f"{v:+.1%}" if np.isfinite(v) else "-" for v in pv[h]]
        what = ("all scored forecasts" if slice_ == "all" else
                "only forecasts made after a weak NE monsoon (last Oct-Dec rain < 75% of normal) for a "
                "target month in Jan-May")
        out.append(f"\n**{model}: pinball change from adding weather features, {what}** (negative = better)\n")
        out.append(md_table(tbl))
    return out


def backtest_markdown(res: BacktestResult, synthetic: bool = False,
                      commodity_category: dict | None = None) -> str:
    from farm.analysis.report import md_table
    cfg = res.config
    out = ["# Forecast backtest\n"]
    if synthetic:
        out.append("> **SYNTHETIC DATA.** These numbers measure the models on `farm dev-synth` prices "
                   "and say nothing about real mandi prices. Re-run on real data.\n")
    out.append(f"Generated {datetime.now():%Y-%m-%d %H:%M}. Rolling-origin backtest: "
               f"{len(res.folds)} folds ({', '.join(str(f['test_year']) for f in res.folds) or 'none'}), "
               f"horizons {cfg.horizons[0]}-{cfg.horizons[-1]} months, {res.seconds:.0f}s. "
               f"Selection: a learned model must beat seasonal-naive's pinball loss by >= {cfg.margin:.0%} "
               f"over >= {cfg.min_origins} origins; < {cfg.min_history_months} months of history -> "
               "climatology. How to read this: docs/accuracy.md.\n")
    hl = headline(res)
    if not hl.empty:
        out.append("**Chosen model, number of commodities per horizon:**\n")
        h2 = hl.reset_index()
        h2.columns = ["model"] + [f"h{c}" for c in hl.columns]
        out.append(md_table(h2))
    met = res.metrics
    if met.empty:
        out.append("\n_No backtest folds could run (need at least "
                   f"{cfg.min_train_years + 1} years of monthly history)._\n")
        return "\n".join(out)
    pooled = metrics(res.preds, by=("commodity", "h", "model"))
    out.append("\n## Per crop\n")
    out.append("Cells: `MAPE% / coverage / skill` pooled over the commodity's scopes "
               "(coverage target 0.80; skill > 0 = better than seasonal-naive). `*` = chosen model.\n")
    for c in sorted(pooled["commodity"].unique()):
        p = pooled[pooled["commodity"] == c]
        ch = res.selection["choices"].get(c, {})
        out.append(f"### {c}\n")
        out.append(f"**Verdict:** {verdict(ch)}\n" if ch else "")
        tbl = []
        for m in MODELS:
            q = p[p["model"] == m].set_index("horizon")
            if q.empty:
                continue
            row = {"model": m}
            for h in cfg.horizons:
                if h in q.index:
                    star = "*" if ch.get(str(h), {}).get("model") == m else ""
                    row[f"h{h}"] = (f"{star}{q.at[h, 'mape'] * 100:.0f}% / {q.at[h, 'coverage']:.2f} / "
                                    f"{q.at[h, 'skill']:+.2f}")
                else:
                    row[f"h{h}"] = "-"
            tbl.append(row)
        out.append(md_table(pd.DataFrame(tbl)))
    out.extend(weather_markdown(res, synthetic, commodity_category))
    return "\n".join(out)
