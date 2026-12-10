"""The four forecast models. All predict quantiles q10/q50/q90 of the log return
``y = log(price[t+h]) - log(price[t])``.

* ``climatology``     no conditioning: the empirical q10/q50/q90 of this series' log price
                      in the target calendar month over the training years (>= 3 years),
                      minus lp0. The monthly analogue of farm.analysis.harvest_dist - i.e.
                      what the planner used before any forecasting existed.
* ``seasonal_naive``  same month last year, scaled by the last 12 months' trend
                      (``sn_point``, see features.py); quantiles = point + empirical
                      quantiles of its training residuals per (commodity, h) (pooled per h
                      when a commodity has < 30 residuals).
* ``gbm_quantile``    sklearn HistGradientBoostingRegressor(loss="quantile"), one model per
                      quantile, pooled over all commodities/scopes/horizons (commodity and
                      scope kind are categorical features). Training rows are capped at
                      ``max_train_rows`` (random sample, fixed seed) to bound runtime.
                      sklearn only - no lightgbm/xgboost (libomp trouble on macOS).
* ``ridge``           cheap linear check: one Ridge per horizon on the numeric features
                      (median-imputed + missing indicators, standardised); quantiles from
                      training residuals like seasonal_naive.

Interface: ``m.fit(train_rows, panel_upto_cutoff)``; ``m.predict(rows) -> DataFrame``
with columns q10, q50, q90 aligned to ``rows.index`` (NaN where the model cannot predict).
Quantile crossing is fixed by sorting.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from farm.forecast.features import CATEGORICAL_FEATURES, NUMERIC_FEATURES

# The learned models take their numeric feature list as an argument (``features``):
# NUMERIC_FEATURES (with the weather block) by default, BASE_NUMERIC_FEATURES for
# ``--no-weather`` / forecast.use_weather: false.

QCOLS = ["q10", "q50", "q90"]
QS = (0.1, 0.5, 0.9)
MIN_CLIM_YEARS = 3
MIN_RESID = 30


def _sorted(a: np.ndarray) -> np.ndarray:
    return np.sort(a, axis=1)


def _frame(a: np.ndarray, index) -> pd.DataFrame:
    return pd.DataFrame(a, index=index, columns=QCOLS)


class Climatology:
    name = "climatology"

    def fit(self, train: pd.DataFrame, panel: pd.DataFrame) -> "Climatology":
        d = panel.dropna(subset=["price"]).assign(cal_month=lambda x: x["month"].dt.month,
                                                  lp=lambda x: np.log(x["price"]))
        g = d.groupby(["commodity", "scope", "cal_month"])["lp"]
        q = g.quantile(list(QS)).unstack()
        q.columns = QCOLS
        q = q[g.size() >= MIN_CLIM_YEARS]
        self.table = q
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        key = pd.MultiIndex.from_arrays([rows["commodity"], rows["scope"], rows["target_month"].dt.month])
        q = self.table.reindex(key).to_numpy() - rows["lp0"].to_numpy()[:, None]
        return _frame(q, rows.index)


class _ResidualQuantiles:
    """Empirical residual quantiles per (commodity, h), falling back to pooled per h."""

    def fit_resid(self, train: pd.DataFrame, point: np.ndarray) -> None:
        r = pd.DataFrame({"commodity": train["commodity"].to_numpy(), "h": train["h"].to_numpy(),
                          "e": train["y"].to_numpy() - point}).dropna()
        gc = r.groupby(["commodity", "h"])["e"]
        qc = gc.quantile(list(QS)).unstack()
        self.by_c = qc[gc.size() >= MIN_RESID]
        self.by_h = r.groupby("h")["e"].quantile(list(QS)).unstack()

    def resid(self, rows: pd.DataFrame) -> np.ndarray:
        k = pd.MultiIndex.from_arrays([rows["commodity"], rows["h"]])
        a = self.by_c.reindex(k).to_numpy() if len(self.by_c) else np.full((len(rows), 3), np.nan)
        b = self.by_h.reindex(rows["h"]).to_numpy() if len(self.by_h) else np.full((len(rows), 3), np.nan)
        return np.where(np.isnan(a), b, a)


class SeasonalNaive(_ResidualQuantiles):
    name = "seasonal_naive"

    def fit(self, train: pd.DataFrame, panel: pd.DataFrame) -> "SeasonalNaive":
        self.fit_resid(train, train["sn_point"].to_numpy())
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        q = rows["sn_point"].to_numpy()[:, None] + self.resid(rows)
        return _frame(_sorted(q), rows.index)


class RidgeModel(_ResidualQuantiles):
    name = "ridge"

    def __init__(self, alpha: float = 10.0, features: list[str] | None = None) -> None:
        self.alpha = alpha
        self.features = list(features or NUMERIC_FEATURES)

    def _pipe(self):
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import Ridge
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        return make_pipeline(SimpleImputer(strategy="median", add_indicator=True,
                                           keep_empty_features=True),
                             StandardScaler(), Ridge(alpha=self.alpha))

    def fit(self, train: pd.DataFrame, panel: pd.DataFrame) -> "RidgeModel":
        self.models = {}
        point = np.full(len(train), np.nan)
        cols = [c for c in self.features if c != "h"]
        self.cols = cols
        for h, idx in train.groupby("h").indices.items():
            sub = train.iloc[idx]
            if len(sub) < 50:
                continue
            m = self._pipe().fit(sub[cols].to_numpy(dtype=float), sub["y"].to_numpy())
            self.models[h] = m
            point[idx] = m.predict(sub[cols].to_numpy(dtype=float))
        self.fit_resid(train, point)
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        point = np.full(len(rows), np.nan)
        for h, idx in rows.groupby("h").indices.items():
            if h in self.models:
                point[idx] = self.models[h].predict(rows.iloc[idx][self.cols].to_numpy(dtype=float))
        q = point[:, None] + self.resid(rows)
        return _frame(_sorted(q), rows.index)


class GBMQuantile:
    name = "gbm_quantile"

    def __init__(self, categories: dict[str, list[str]] | None = None, max_train_rows: int = 60_000,
                 max_iter: int = 150, seed: int = 0, features: list[str] | None = None) -> None:
        self.features = list(features or NUMERIC_FEATURES)
        self.categories = categories or {}
        self.max_train_rows = max_train_rows
        self.max_iter = max_iter
        self.seed = seed

    def _X(self, rows: pd.DataFrame) -> np.ndarray:
        num = rows[self.features].to_numpy(dtype=float)
        cats = []
        for c in CATEGORICAL_FEATURES:
            levels = self.categories.get(c) or sorted(rows[c].unique())
            self.categories[c] = levels
            code = pd.Categorical(rows[c], categories=levels).codes.astype(float)
            code[code < 0] = np.nan
            cats.append(code)
        return np.column_stack([num] + cats)

    def fit(self, train: pd.DataFrame, panel: pd.DataFrame) -> "GBMQuantile":
        from sklearn.ensemble import HistGradientBoostingRegressor
        t = train
        if len(t) > self.max_train_rows:
            t = t.sample(self.max_train_rows, random_state=self.seed)
        X = self._X(t)
        y = t["y"].to_numpy()
        mask = np.zeros(X.shape[1], dtype=bool)
        mask[len(self.features):] = True
        self.models = []
        for q in QS:
            m = HistGradientBoostingRegressor(
                loss="quantile", quantile=q, max_iter=self.max_iter, learning_rate=0.06,
                max_leaf_nodes=15, min_samples_leaf=40, l2_regularization=1.0,
                categorical_features=mask, early_stopping=False, random_state=self.seed)
            self.models.append(m.fit(X, y))
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        X = self._X(rows)
        q = np.column_stack([m.predict(X) for m in self.models])
        return _frame(_sorted(q), rows.index)


def make_models(names, categories: dict[str, list[str]], max_train_rows: int, seed: int = 0,
                features: list[str] | None = None) -> dict:
    """``features`` = numeric inputs of the learned models (default NUMERIC_FEATURES)."""
    out = {}
    for n in names:
        if n == "climatology":
            out[n] = Climatology()
        elif n == "seasonal_naive":
            out[n] = SeasonalNaive()
        elif n == "gbm_quantile":
            out[n] = GBMQuantile(categories=dict(categories), max_train_rows=max_train_rows, seed=seed,
                                 features=features)
        elif n == "ridge":
            out[n] = RidgeModel(features=features)
        else:
            raise ValueError(f"unknown model {n!r}")
    return out
