"""Monthly price forecasting, measured honestly.

We cannot make a forecast "accurate"; we can measure how accurate it was in the past and
only use a model where it beat simple baselines. Modules:

* :mod:`farm.forecast.series`    monthly panel: one price series per (commodity, scope)
* :mod:`farm.forecast.features`  every feature and target, in one place (``FEATURES``)
* :mod:`farm.forecast.models`    climatology, seasonal_naive, gbm_quantile, ridge
* :mod:`farm.forecast.backtest`  rolling-origin backtest, metrics, conservative model selection
* :mod:`farm.forecast.predict`   ``farm forecast``: latest forecast + staleness labels
* :mod:`farm.forecast.integrate` sampling a quantile forecast for harvest_dist / simulate

See docs/accuracy.md for how to read the outputs.
"""

HORIZONS = tuple(range(1, 10))      #: months ahead (crop durations run 1-9 months)
MAX_H = max(HORIZONS)
QUANTILES = (0.1, 0.5, 0.9)
MODELS = ("climatology", "seasonal_naive", "gbm_quantile", "ridge")
LEARNED = ("gbm_quantile", "ridge")
BASELINES = ("climatology", "seasonal_naive")
BEYOND_LABEL = "beyond tested range — climatology only"
