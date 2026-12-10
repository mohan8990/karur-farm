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
from farm.forecast.features import attach_seasonal_index, build_rows, seasonal_index_table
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


@dataclass
class BacktestResult:
    preds: pd.DataFrame
    metrics: pd.DataFrame
    selection: dict
    folds: list = field(default_factory=list)
    seconds: float = 0.0
    config: BacktestConfig = field(default_factory=BacktestConfig)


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
                 cfg: BacktestConfig | None = None, log: Log = lambda m: None) -> BacktestResult:
    cfg = cfg or BacktestConfig()
    t0 = time.monotonic()
    rows = build_rows(panel, bench, cfg.horizons)
    hist = history_months(panel)
    if rows.empty:
        sel = select_models(pd.DataFrame(), hist, cfg)
        return BacktestResult(pd.DataFrame(), pd.DataFrame(), sel, [], time.monotonic() - t0, cfg)
    cats = categories(rows)
    years = sorted(rows["origin"].dt.year.unique())
    first, last = years[0], years[-1]
    fold_years = list(range(first + cfg.min_train_years, last))
    if cfg.max_folds:
        fold_years = fold_years[-cfg.max_folds:]
    preds, folds = [], []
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
        models = make_models(cfg.models, cats, cfg.max_train_rows, cfg.seed)
        preds.append(fit_predict(models, train, test, panel_cut).assign(fold=Y + 1))
        folds.append({"train_through": Y, "test_year": Y + 1, "train_rows": int(len(train)),
                      "test_rows": int(len(test)), "seconds": round(time.monotonic() - f0, 1)})
        log(f"  fold train<= {Y} -> test {Y + 1}: {len(train):,} train rows, {len(test):,} test rows, "
            f"{folds[-1]['seconds']}s")
    pr = pd.concat(preds, ignore_index=True) if preds else pd.DataFrame()
    pr = common_rows(pr)
    met = metrics(pr)
    sel = select_models(pr, hist, cfg)
    return BacktestResult(pr, met, sel, folds, round(time.monotonic() - t0, 1), cfg)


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


def write_reports(res: BacktestResult, reports: Path, synthetic: bool = False) -> list[Path]:
    reports.mkdir(parents=True, exist_ok=True)
    pq = reports / "forecast_backtest.parquet"
    res.metrics.to_parquet(pq, index=False)
    js = reports / "forecast_selection.json"
    sel = dict(res.selection)
    sel["synthetic_data"] = synthetic
    sel["folds"] = res.folds
    sel["config"] = {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(res.config).items()}
    sel["seconds"] = res.seconds
    js.write_text(json.dumps(sel, indent=2, default=str), encoding="utf-8")
    md = reports / "forecast_backtest.md"
    md.write_text(backtest_markdown(res, synthetic), encoding="utf-8")
    return [pq, js, md]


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


def backtest_markdown(res: BacktestResult, synthetic: bool = False) -> str:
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
    return "\n".join(out)
