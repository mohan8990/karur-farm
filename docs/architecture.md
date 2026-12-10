# Architecture

This document describes the system as the code implements it (December 2026). Every
statement points at a module, so you can check it. Where this document and the code
disagree, the code wins; please fix the document.

Contents:

1. [Decision framing](#1-decision-framing)
2. [Pipeline layers](#2-pipeline-layers)
3. [Data](#3-data)
4. [Models](#4-models)
5. [Simulator and optimiser](#5-simulator-and-optimiser)
6. [Known weaknesses and assumptions](#6-known-weaknesses-and-assumptions)
7. [How to verify each layer yourself](#7-how-to-verify-each-layer-yourself)

---

## 1. Decision framing

**This is a planting-calendar optimiser, not a price predictor.**

The decision is which crop goes on which of ~30 plots of ~0.3 acre, and when, over the
next 12 months. The output is a calendar (`reports/plan.csv`) and its risk profile
(`reports/plan_summary.json`): expected margin, p10 (a 1-in-10 bad year), probability of
a loss and the maximum cash drawdown.

The core question is never "what will tomato cost in March?". It is "across the price
outcomes we have seen for a tomato harvest window that starts in March, and the yields and
costs we expect, how much do we make, and how bad is a bad year?". Three ideas follow from
that:

* **Distributions, not points.** For each crop and planting date the system builds the
  distribution of the harvest-window mandi price over past years
  (`farm/analysis/harvest_dist.py`) and turns it into a margin distribution.
* **Correlation matters.** A bad onion year hits every onion plot at once. The simulator
  applies one historical year to every planting in a draw (section 5), so the calendar's
  risk is measured with the correlation that actually existed.
* **Staggering is the main lever.** Spreading plantings of one crop over several weeks
  spreads harvests over several price windows. That cuts variance without needing any
  forecast. The optimiser enforces it (`min_gap_days`, `max_plots_per_batch`,
  `max_share`).

Forecasting (`farm/forecast/`) is an **optional overlay**. A backtested quantile forecast
can replace or blend with the historical distribution, but only where it was tested (1-9
months from the last data month) and only where a learned model beat simple baselines by a
margin. With CEDA's ~13-month lag that is currently nowhere, so the plan runs on history.
See `docs/accuracy.md`.

---

## 2. Pipeline layers

`farm refresh` (`farm/pipeline.py::run_refresh`) runs the layers in this order and
records each in `reports/refresh_status.json`. Each layer also has its own CLI command
(`farm/cli.py`).

### 2.1 Ingest

| module | input | output |
|---|---|---|
| `farm/ingest/ceda.py` (primary prices) | CEDA JSON API `POST /api/prices`, `/api/quantities` at `agmarknet.ceda.ashoka.edu.in`; ids in `config/ceda_ids.yaml`; crop list in `config/crops.yaml` | raw JSON per request in `data/raw/ceda/<endpoint>/<d\|m>/<commodity>/c<id>-s<state>-d<district>/<start>_<end>.json`; daily rows in `data/parquet/ceda/<commodity>.parquet`; state-level monthly rows in `data/parquet_long/ceda_monthly/<commodity>.parquet`; run summary in `data/raw/ceda/last_ingest.json` |
| `farm/ingest/weather.py` (weather history) | Open-Meteo archive API (ERA5) for every point in `config/weather_points.yaml` | raw JSON per decade chunk in `data/raw/weather/archive/<point>/<start>_<end>.json`; daily `data/parquet/weather/<point>.parquet` (date, rain_mm, tmax, tmin, et0); `data/parquet/weather/monthly.parquet` |
| `farm/ingest/csv_import.py` | an Agmarknet 2.0 export or CEDA CSV downloaded by hand (`farm ingest --from-csv`) | `data/parquet/csv_import/<file>.parquet` |
| `farm/ingest/synth.py` (development only) | `config/crops.yaml`, `config/markets.yaml`, `config/weather_points.yaml` | SYNTHETIC prices in `data/parquet/synthetic/<commodity>.parquet`, SYNTHETIC weather in `data/parquet/synthetic/weather/` |
| `farm/ingest/agmarknet.py` | (legacy) | refuses to scrape (Agmarknet 2.0 has a captcha); its HTML-grid parser is reused by the CSV importer |

**CEDA request plan** (`plan_requests`, `plan_profile`). One request per (endpoint,
commodity id, state/district, calendar-year chunk) for daily data from 2015, and 5-year
chunks of state-level monthly data from 2006. Profiles: `quick` = daily prices only for
Karur, Dindigul, Tiruppur, Tiruchirappalli and Coimbatore x tier A/B crops, plus Nashik onion
and the monthly history (~4,000 requests); `full` = everything, 13 districts, arrivals and
supplementary series (~17,500).

**CEDA fetching** (`fetch_all`, `fetch`, `CedaClient`, `RateLimiter`). Requests that are
cached are read directly. Requests that need the network run on a thread pool
(`--workers`, default 4). Every attempt takes a token from one shared token bucket
(`--rate`, default 6 requests/second across all workers; `--sleep S` is a deprecated alias
for `--rate 1/S`). Each request retries 4 times with exponential backoff (3, 6, 12, 24 s),
also on HTTP 429 and 5xx. A chunk that returns exactly 500 rows may have hit a row cap: it
is logged, recorded in `capped_chunks` and split in half recursively (up to depth 8).
Cache files are written atomically (temp file, fsync, `os.replace`). Normalising and Parquet
writing happen after all fetching, serially and in plan order, so a concurrent run produces
the same Parquet as a serial one (`tests/test_ingest_concurrency.py`). Ctrl-C sets a stop
flag, cancels queued requests, lets in-flight ones finish, writes `"interrupted": true`
to `last_ingest.json` and exits with code 130; the next run resumes from the cache.

**CEDA cache policy** (`CachePolicy`, `needs_fetch`). A missing chunk is fetched. A chunk
ending more than `recent_days` before today is closed and never fetched again. In
`farm refresh`, `recent_days` is 400 because CEDA lags ~13 months, so last year's chunk is
the one still filling in. An open chunk is fetched again when its cache is older than 20 h.
`--full` ignores the cache. Each `<commodity>.parquet` is rebuilt from every cached chunk
of the full plan, so a quick refresh never drops districts an earlier full ingest fetched.

**Normalisation** (`normalise_rows`, `farm/schema.py`). Columns `date, state, district,
market, commodity, variety, grade, min_price, max_price, modal_price` (Rs/quintal),
`arrivals_tonnes`, `source`. CEDA rows get market `"<district> (all markets)"`, variety `""`
and grade `"ceda:<commodity id>"`.

**Weather ingest** (`run_weather_ingest`). Decade chunks 1990-1999, 2000-2009, 2010-2019,
2020-<last year>, plus the current year. A chunk is closed once it was fetched more than 10
days after its end (ERA5 lags ~5 days); only open chunks (the current year) are fetched
again, when older than 20 h. 7 points x 5 chunks = 35 requests the first time.

### 2.2 Database

`farm/db.py::build_db` (`farm build-db`) builds `data/karur.duckdb`:

* table `prices`: every directory under `data/parquet/` except `weather/` (top-level files
  only, so `synthetic/weather/` is not read as prices). Synthetic data is included only if no
  real source exists (`--include-synthetic auto|yes|no`). One row per (date, state,
  district, market, commodity, variety, grade, source); per-market CSV rows replace the CEDA
  district average for the same date, state, district and commodity.
* table `prices_monthly`: `data/parquet_long/*/*.parquet` (CEDA state-level monthly).
* table `meta`: build time.

`farm/db.py::load_prices` returns the `prices` frame plus its sources, and every command
prints a SYNTHETIC banner when synthetic rows are in it.

### 2.3 Seasonality

`farm/analysis/seasonality.py` (`farm seasonality`): monthly seasonal index (month median /
annual median, per market, years with >= 8 months) and year-over-year volatility.
Outputs: `reports/seasonality_index.csv`, `seasonality_summary.csv`, `seasonality.png`. The
forecast reuses the same index definition as a feature.

### 2.4 Forecast panel, backtest and forecast

| module | role | output |
|---|---|---|
| `farm/forecast/series.py` | monthly panel: one modal-price series per (commodity, scope); scopes `district:<name>` (each district with a local market), `local` (the basket the planner uses), `state:TN` (CEDA monthly history from 2006 where present, else the median of all TN rows); Nashik onion benchmark | in memory |
| `farm/forecast/features.py` | every feature and the target (section 4.1); weather inputs from `farm/ingest/weather.py` and `farm/forecast/outlook.py` | in memory |
| `farm/forecast/models.py` | the four models (section 4.2) | in memory |
| `farm/forecast/backtest.py` | rolling-origin backtest, metrics, selection, weather comparison (`farm backtest`) | `reports/forecast_backtest.parquet`, `forecast_backtest.md`, `forecast_selection.json`, `forecast_weather_comparison.parquet` |
| `farm/forecast/predict.py` | latest q10/q50/q90 per crop x scope x horizon with the selected model, STALENESS label (`farm forecast`) | `reports/forecast_latest.parquet`, `forecast_latest.md` |
| `farm/forecast/integrate.py` | turns the forecast into harvest-price samples for harvest-dist and simulate | in memory |

### 2.5 Harvest distribution

`farm/analysis/harvest_dist.py` (`farm harvest-dist --all`): for each enabled crop x
allowed planting month, the harvest-window price per past year, p10/median/p90, breakeven
and share of years below breakeven, and which price model produced it. Output:
`reports/harvest_dist.csv`.

### 2.6 Simulate and optimise

`farm/analysis/simulate.py` (`farm simulate`): section 5. Outputs: `reports/plan.csv`,
`plan_summary.json`, `calendar.png`.

### 2.7 Report, status and UI

* `farm/analysis/report.py` (`farm report`): `reports/latest.md` with the data source,
  seasonality, harvest distributions, the plan, assumptions and a Forecasting section
  (staleness, model choice, weather verdict).
* `farm/pipeline.py`: `reports/refresh_status.json` (steps, timings, row counts, data source,
  latest date, warnings, weather ingest result); `farm status` prints it.
* `farm/web/` (`farm serve`, the primary UI): a FastAPI app. `services.py` builds each page's
  JSON from the same functions the CLI uses (`farm.pipeline.step_*`, `farm/ui/helpers.py`,
  `harvest_dist`, `simulate`, `forecast.predict`) and caches the price frame and configs on
  file mtimes; `commands.py` wraps every CLI command as a background job; `jobs.py` runs one
  job at a time (a second start is HTTP 409), captures the `log` callback plus `farm.*`
  logging records, streams them over SSE and cancels through a `threading.Event` that the
  CEDA fetch (`run_ingest(stop=...)`) and `run_refresh(stop=...)` honour; `yaml_edit.py`
  edits numeric leaves of `crops.yaml` / `forecast.yaml` line by line, so comments and
  anchors survive, re-validates with the real loader and logs to
  `config/crops_changes.jsonl`. Optimiser runs started from the UI are kept in
  `reports/plan_runs/` (last 20) for side-by-side comparison. `recommend.py` serves the
  Today page: `GET /api/recommend?months=3&max_ploss=0.3&irrigation=flood` scores every
  enabled sub-annual crop for each of the next N planting months with the optimiser's own
  `PriceBook` + `make_option` (weekly slots 1/8/15/22; the planting window is every slot
  within 10% of the best one), splits the candidates by soil, ranks them by expected margin
  per acre, drops those above the P(loss) cap, and explains each with the harvest months'
  seasonal index and how many past years cleared breakeven. The computation (~2-3 s on the
  synthetic data) is cached per inputs on the mtimes of the database, crops.yaml, plots.yaml,
  the forecast and the seasonal index; the downside filter is applied after the cache.
  `GET /api/attention` lists what needs fixing (no or synthetic data, stale real data, a
  failed refresh or job, an interrupted ingest, placeholder costs for crops in the plan, a
  weather-rule warning on the *cached* forecast) with the action that fixes each, plus the
  one "Update" action: a quick refresh when CEDA was last fetched more than 20 h ago,
  otherwise a re-model of the data on disk. The React sources are in `web/` and the built
  bundle in `farm/web/static/` (served at `/`, SPA fallback). UI theme: red-soil
  terracotta / leaf green / ochre / crimson on warm off-white (`web/src/index.css`), Source
  Sans 3 and Noto Sans Tamil bundled in `web/src/fonts/` (offline, SIL OFL), one colour per
  crop from an 8-slot validated palette (`web/src/lib/colors.ts`).
* `farm/ui/app.py` + `farm/ui/helpers.py` (`farm ui`, LEGACY): Streamlit pages Overview (with a
  current-season rain line), Crop catalog, Prices, Harvest window, Forecast, Weather
  (16-day forecast, rule-based advisory, 90-day rain vs normal), Planting calendar, Plots.
  The helpers are plain pandas and are unit-tested without Streamlit; the web app reuses them.

---

## 3. Data

### 3.1 Used

| data | source | granularity | role |
|---|---|---|---|
| Mandi prices (min/max/modal, Rs/quintal) | CEDA Agmarknet mirror, Ashoka University (`farm ingest`) | daily, district average over markets; 2015 onward, sparse for some districts; ~13-month lag | harvest-window price distributions; the forecast target; seasonality |
| Arrivals (tonnes, unit UNVERIFIED) | CEDA `/api/quantities` (full profile only) | daily, district | forecast features `arr_*` |
| State-level monthly prices | CEDA, `calculation_type: m` | monthly, Tamil Nadu (and Maharashtra for onion), 2006 onward | `state:TN` forecast series (longest history, most backtest folds); `state_*` features |
| Nashik onion | CEDA (district 516) | daily | onion benchmark features `bench_spread`, `bench_chg3` |
| Recent per-market prices | Agmarknet 2.0 exports downloaded by hand (captcha) | daily, per market, with variety | fills the CEDA lag; replaces CEDA district averages on the same dates |
| Weather history: rain, tmax, tmin, ET0 | Open-Meteo archive API = ERA5 reanalysis (`farm ingest`) | daily, ~25 km grid, 1990 onward, ~5-day lag; farm point, 5 district centroids, Nashik | monthly anomalies vs 1991-2020 normals -> forecast features (section 4.1); Overview and Weather page |
| 16-day weather forecast | Open-Meteo forecast API (Weather page, live) | daily, 16 days | rule-based field advisory only; not used by any model |
| IMD seasonal monsoon outlooks | IMD press releases and press reports, entered by hand in `config/outlook.yaml` with URLs | one category per season (NE: South Peninsular India; SW: all-India April forecast), 2016-2026 | `outlook_cat` forecast feature, as issued |
| Minimum support price (paddy) + TN incentive, sugarcane FRP | `data/manual/paddy_msp.csv`, `sugarcane.csv` (CACP / PIB / RBI handbook URLs in the files) | annual | price floors |
| Gloriosa seed prices | `data/manual/gloriosa.csv` (news reports, Lok Sabha) | annual, sparse | `manual_annual` price model |
| Agronomy and costs | `config/crops.yaml`: TNAU crop production guide, TNAU cost of cultivation pages, studies (URLs in each crop's `sources:` map); everything else PLACEHOLDER | per crop | durations, seasons, yields, costs, soils, labour |
| Plot layout | `config/plots.yaml` (PLACEHOLDER layout: 22 red, 8 clay plots) | per plot | optimiser constraints |
| Synthetic prices and weather | `farm dev-synth` | daily | development and CI only; always labelled |

### 3.2 Available but unused

| data | what it is | access notes | how it could help |
|---|---|---|---|
| **HAPIS** (Horticulture Area Production Information System, NHB / MoA&FW) | district-level area and production of horticulture crops, annual | web portal with report forms; no documented API; annual and late | supply-side context: area shocks for tomato/onion/chilli |
| **UPAg** (Unified Portal for Agricultural Statistics, MoA&FW) | crop area, production, prices; weekly kharif/rabi sowing progress | web dashboards with downloads; some parts need registration; weekly sowing is state-level | early signal of supply: sowing area vs normal months before harvest |
| **IMD gridded rainfall** and district statistics (IMD Pune; CRIS) and **WINDS** (MoA&FW Weather Information Network Data System, block-level gauges/AWS) | station-based 0.25-degree daily rainfall since 1901; district weekly/seasonal departures; dense local gauges | gridded files are free binary downloads from imdpune.gov.in; district reports are HTML/PDF; WINDS access is restricted to government users so far | station-based rain to replace or check ERA5 (reanalysis rain is modelled and smooths convective storms) |
| **DGFT export policy** | notifications on onion export bans, minimum export prices, duties | PDFs on dgft.gov.in; would need a hand-kept event list like `outlook.yaml` | onion price regime changes; an `export_ban` / `mep` feature |
| **NHRDF** (National Horticultural Research and Development Foundation, Nashik) | onion arrivals, prices, stock and crop reports | PDFs and web pages; irregular | Nashik supply and storage stocks for onion |
| **DCA Price Monitoring** (Department of Consumer Affairs) | daily retail and wholesale prices of essential commodities (incl. onion, tomato) at several hundred centres | fcainfoweb.nic.in report forms; downloadable tables | longer and fresher retail series (no 13-month lag); retail-to-mandi spread |
| **eNAM** | electronic national market trades (min/modal/max, quantity) for integrated APMCs | dashboards on enam.gov.in; coverage of the target Tamil Nadu mandis UNVERIFIED | fresher prices than CEDA where the mandi trades on eNAM |
| **TNAU DEMIC** (Domestic and Export Market Intelligence Cell) | pre-sowing and pre-harvest price forecasts for Tamil Nadu crops (onion, tomato, turmeric, ...) | press notes on agritech.tnau.ac.in (HTML/PDF), a few per season | an expert benchmark to score against the backtest, or an `outlook`-style feature as issued |

---

## 4. Models

### 4.1 Features

All features live in `farm/forecast/features.py` (its docstring is the authoritative
table). One row = (commodity, scope, origin month t, horizon h). `lp` = log monthly modal
price of the series; `lp0` = lp at t. A month needs >= 3 daily observations
(`series.MIN_DAYS`), and each series is on a complete monthly grid so `shift(k)` means k
months.

| feature | definition |
|---|---|
| `lp0` | log price at the origin |
| `lag_k` (k = 1, 2, 3, 6, 12) | lp[t-k] - lp0 |
| `rm_k` (k = 3, 6, 12) | mean(lp[t-k+1..t]) - lp0 |
| `rs_k` (k = 3, 6, 12) | std(lp[t-k+1..t]) |
| `rel12` | lp0 - mean(lp[t-11..t]) |
| `yoy` | lp0 - lp[t-12] |
| `moy_sin`, `moy_cos` | origin calendar month, cyclical |
| `tgt_sin`, `tgt_cos` | target calendar month (t+h), cyclical |
| `si_target` | log seasonal index of the target month (recomputed from the training window in each fold) |
| `si_delta` | si_target - log seasonal index of the origin month |
| `arr_rel_0/1/2` | log arrivals at t, t-1, t-2 minus their 12-month mean |
| `arr_trend3` | mean(log arr[t-2..t]) - mean(log arr[t-5..t-3]) |
| `state_spread` | lp_state[t] - lp0 (NaN for the state series) |
| `state_chg3` | lp_state[t] - lp_state[t-3] |
| `bench_spread`, `bench_chg3` | Nashik onion: lp_Nashik[t] - lp0, lp_Nashik[t] - lp_Nashik[t-3] (onion only) |
| `h` | horizon in months |
| `commodity`, `scope_kind` | categorical (pooled training) |
| `rain_anom_1` | rain anomaly of month t at the series' weather point: log((rain+1)/(normal+1)), normal = 1991-2020 mean for that calendar month |
| `rain_anom_3` | the same pooled over t-2..t |
| `ne_anom_last` | pooled anomaly of the last completed NE monsoon (Oct-Dec of year(t) if t is December, else of year(t)-1) |
| `swm_anom_last` | pooled anomaly of the last completed SW monsoon (Jun-Sep of year(t) if month(t) >= 9, else year(t)-1) |
| `tmax_anom_1` | mean daily tmax of month t minus normal (deg C) |
| `et0_anom_3` | log((sum ET0 t-2..t + 1)/(sum normal + 1)) |
| `bench_rain_anom_3` | `rain_anom_3` at Nashik (onion only) |
| `outlook_cat` | IMD outlook as issued: latest outlook published on or before the last day of month t for a season not yet ended (`farm/forecast/outlook.py`); below -1, normal 0, above +1; NaN if none |

Weather point of a series (`config/weather_points.yaml`): the district centroid for
`district:` series of Karur, Dindigul, Tiruppur, Tiruchirappalli/Trichy and Coimbatore; the
farm point for `local`, `state:TN` and every other district. Weather features use only
complete months; all are NaN without weather data. The weather block is switched by
`config/forecast.yaml` `forecast.use_weather` (default true) or `farm backtest
--no-weather`.

**Target**: `y = lp[t+h] - lp0` (log return); the price level is `price_t x exp(y)`.
Baseline helper: `sn_point = lp[t+h-12] - lp0 + trend12`, with `trend12 = log
mean(price[t-11..t]) - log mean(price[t-23..t-12])`.

### 4.2 The four models (`farm/forecast/models.py`)

All four predict q10, q50 and q90 of `y` for horizons 1-9 months.

| model | what it does |
|---|---|
| `climatology` | No conditioning. Empirical q10/q50/q90 of this series' log price in the target calendar month over the training years (>= 3 years), minus lp0. The monthly analogue of `harvest_dist`. |
| `seasonal_naive` | Point = `sn_point` (same month last year x 12-month trend). Quantiles = point + empirical quantiles of its training residuals per (commodity, h); pooled per h when a commodity has < 30 residuals. |
| `gbm_quantile` | scikit-learn `HistGradientBoostingRegressor(loss="quantile")`, one model per quantile, pooled across all commodities, scopes and horizons (commodity and scope kind categorical). 150 iterations, learning rate 0.06, 15 leaves, min 40 samples per leaf, L2 1.0. Training rows capped at `max_train_rows` (60,000, random sample, fixed seed). sklearn only (no lightgbm/xgboost: libomp on macOS). |
| `ridge` | One `Ridge(alpha=10)` per horizon on the numeric features (median-imputed with missing indicators, standardised); quantiles from training residuals as for seasonal_naive. A cheap check on the GBM. |

Quantile crossing is fixed by sorting.

### 4.3 Rolling-origin backtest (`farm/forecast/backtest.py`)

For every year Y from (first year + 4) to (last year - 1): train on rows whose origin AND
target month are <= December of Y, then forecast every origin month of Y+1 at every
horizon. The seasonal index is recomputed inside each fold. All models are scored on the
same rows: only (series, origin, h) where both baselines can predict.

Metrics per (commodity, scope, horizon, model):

* **MAPE**: mean of |price_t x exp(q50) - actual| / actual. "Typically off by this share."
* **pinball loss**: the quantile loss at 0.1, 0.5 and 0.9 on the log-return scale, averaged.
  It rewards a band that is both narrow and right.
* **coverage**: share of actuals inside [q10, q90]; should be ~0.80.
* **skill**: 1 - pinball / pinball(seasonal_naive) on the same rows; > 0 = better than
  seasonal-naive.

**Weather comparison**: in every fold the learned models are also fitted with the other
feature set (without weather when weather is on), on the same rows. Reported per
commodity x horizon, pooled, by crop category, and for the "after a weak NE monsoon"
slice (`ne_anom_last` < log 0.75, target Jan-May). `change` = pinball(with) /
pinball(without) - 1. It does not affect selection.

### 4.4 Selection rule

Per (commodity, horizon), pooled over the commodity's scopes (`choose`):

1. fewer than 36 months of history (`min_history_months`) -> climatology;
2. no backtest evidence -> climatology;
3. otherwise the better baseline (lower pinball of climatology and seasonal_naive), unless a
   learned model has at least 24 distinct backtest origins (`--min-origins`) **and** a
   pinball at least 5% below seasonal_naive's (`--margin`) **and** beats the better
   baseline; then the best such learned model. Both thresholds (and the scored horizons)
   default to `config/forecast.yaml`, editable on the web app's Settings page.

The choice and its evidence go to `reports/forecast_selection.json`, with a plain-English
verdict per commodity in `forecast_backtest.md`.

### 4.5 Forecast and blend (`farm/forecast/predict.py`, `integrate.py`)

`farm forecast` fits the selected models on everything up to the origin (the last month
with data) and predicts horizons 1-9 (`from_origin` rows), plus the next 9 calendar months
after today (`from_today` rows). Any month more than 9 months after the origin is labelled
**"beyond tested range — climatology only"**.

`harvest-dist` and `simulate` take `--method empirical | forecast | blend` (default
`blend`). The forecast is used for a planting only when the harvest month is 1-9 months
after the origin **and** a non-climatology model was selected for that horizon. Otherwise
every method falls back to the empirical distribution and says why (`price_model` column).
Sampling: a piecewise-linear quantile function in log price through (0.1, q10), (0.5, q50),
(0.9, q90), extended linearly with the end slopes, u clipped to [0.02, 0.98]. `blend` is a
50/50 mixture. In the simulator, forecast prices are mapped to historical years by rank
(`rank_mapped`), and each draw is either a "forecast world" or a "history world" for every
crop at once, so the cross-crop year structure survives.

---

## 5. Simulator and optimiser

All in `farm/analysis/simulate.py`.

### 5.1 Margin

Per planting and draw (sub-annual crops):

```
margin = acres x (yield_units x yield_noise x yield_multiplier x price x farmgate_discount
                  - cost_per_acre)
```

* `yield_units`: the configured yield (flood or drip) converted to the price unit
  (quintals, or nuts for coconut).
* `yield_noise`: lognormal with CV `yield_cv` (0.15), independent per planting and draw.
* `yield_multiplier`: 1, except in `scenario` crops' tables.
* `price`: harvest-window price for that draw (5.2), after any price floor.
* `farmgate_discount`: 0.85 by default (PLACEHOLDER; per-crop overrides).
* `cost_per_acre`: the sum of the crop's cost lines (mostly PLACEHOLDERS).

Multi-year crops: establishment cost on the planting date, a recurring cost every year of
life, one harvest per year from `years_to_first_harvest` (scaled by `yield_ramp`) until
`crop_life_years`, each with its own yield noise. Margins are undiscounted; the report adds
an annual-equivalent figure.

**Harvest-window price** (`harvest_dist.py`): window = [plant + duration - harvest_span -
pad, plant + duration + pad], pad = 10 days; per historical year, the median modal price over
every day and local market inside the window (>= 3 observations). Local markets = `role:
local` in `config/markets.yaml`.

### 5.2 Shared-year Monte Carlo

`evaluate` runs `n_draws` (4,000) draws. Each draw picks **one historical year** and
applies it to every agmarknet planting in the calendar (`DrawContext.ydraw`), so a bad
onion year hits every onion plot and a year that was bad for several vegetables is bad for
all of them together. Missing years for a crop/date are filled with that crop/date's median
over available years. Multi-year agmarknet crops use the annual median price over their
harvest months, and harvest k uses historical year (drawn year + k): a block bootstrap
that keeps the year sequence. `manual_annual` crops draw one year of their sparse series
times a mean-preserving lognormal jitter (sigma 0.25), shared by every planting of that
crop harvesting in the same calendar year. `scenario` crops draw one scenario row per
(crop, harvest year). Price floors (paddy MSP + TN incentive, sugarcane FRP) apply to every
draw.

Metrics: expected total margin, p10/p50/p90, probability of a loss, and the maximum
drawdown of the cumulative cash curve (costs on the planting date, revenue at the middle
of each harvest window), mean and p90.

### 5.3 Constraints and defaults

| constraint | default | flag |
|---|---|---|
| Plot soil must be allowed by the crop (red / clay) | from `crops.yaml` / `plots.yaml` | - |
| Planting month must be one of the crop's `planting_months` | from `crops.yaml` | - |
| Sub-annual crops must finish harvesting inside the horizon | 365 days from the 1st of next month | `--start`, `--horizon-days` |
| A crop's share of land-time within the horizon | <= 0.40 | `--max-share` |
| Same-crop plantings on different dates at least this far apart | 14 days | `--min-gap-days` |
| Plots of one crop planted on the same date | <= 2 | `--max-plots-per-batch` |
| Acres planted or harvesting in any 14-day window (labour) | <= 3.0 | `--labour-cap` |
| Multi-year crops | excluded; if included, <= 20% of acreage | `--include-multi-year`, `--max-multi-year-share` |
| Land preparation between crops on a plot | 15 days (PLACEHOLDER) | `turnaround_days` in `crops.yaml` |
| Price evidence for an option | >= 3 historical years (agmarknet), >= 2 (others) | - |
| Max wait before a plot's next planting | 60 days | - |

Labour load of a planting: its full acreage on the planting day; for single-harvest crops
the full acreage on the harvest day; for multi-picking and multi-year crops the acreage
spread evenly over the picking span (acres / max(span, 14) per day).

### 5.4 Greedy with restarts

`build_options` creates every (crop, weekly slot) option inside the horizon with enough
evidence, each with its margin-per-acre distribution. `greedy_plan` fills plots in time
order: the plot that becomes free first picks the feasible option with the best

```
score = (mean - risk_aversion x (mean - p10)) / (wait + days occupied + turnaround)
```

(`risk_aversion` 0.5; 0 = expected value only, 1 = rank by p10). If nothing feasible has a
positive score the plot stays fallow for a week. `optimise` runs 30 restarts (`--restarts`).
Each restart shuffles the order in which plots are visited; every restart after the first
also perturbs the scores (x (1 + 0.25 x N(0,1))). Every candidate plan is evaluated with the same random numbers (common random
numbers). The kept plan is the one with the highest expected margin among plans whose p10
>= `--min-p10` (default 0), else the one with the highest p10. `--calendar my.csv` scores
your own plan with the same evaluator.

---

## 6. Known weaknesses and assumptions

* **Placeholder costs and yields.** Most cost lines and every drip yield in
  `config/crops.yaml` are PLACEHOLDERS (`farm crops --sources` shows which are sourced). A
  perfect price model still gives a wrong margin if the cost is wrong. Fix these first.
* **TNAU yields are upper bounds.** They are research and recommended-practice potentials.
  Expected margins are optimistic until the farm's own yields replace them.
* **Onion variety merge.** CEDA has no variety split, so "onion" mixes big (Bellary) and
  small (sambar) onion, and the small-onion model is priced off the mixed series until
  per-market Agmarknet exports with a variety column are loaded.
* **0.85 farm-gate factor.** One placeholder number for commission, transport and grading
  losses for most crops; real deductions vary by crop, mandi and season.
* **Pooled model.** The GBM is trained across ~50 commodities and all scopes at once. It
  learns shared patterns but can blur crop-specific ones; the per-crop selection only
  limits the damage.
* **13-month lag.** CEDA's archive ends ~13 months before today. Every month after today is
  beyond the tested 9-month horizon, so the plan currently uses the historical distribution
  only. Manual Agmarknet exports are the fix.
* **Weather coupling validated only by backtest.** Weather affects the plan only through the
  backtested forecast. The synthetic generator's monsoon-to-price link is invented; on 10
  synthetic years the GBM did not learn it (it needed ~20 years). There is no
  agronomic model of yield response to rain, heat or water.
* **ERA5 is not a rain gauge.** ~25 km reanalysis; convective rain is smoothed and local
  totals can differ a lot. District centroids are hand-rounded. Normals for 2016-2020
  backtest origins include a few later years.
* **IMD outlook coverage.** The SW outlook on file is all-India, not Tamil Nadu; three NE
  entries come from RMC Chennai or SASCOF; coding is ordinal (below/normal/above).
* **District averages and thin markets.** CEDA averages over a district's markets; one mandi
  can differ, and the farm's own supply is assumed not to move the price.
* **History as the future.** The empirical model treats the ~10 past years as equally
  likely futures: no trend beyond what is in the data, no structural change (new export
  policy, new varieties, new markets).
* **Unverified ids and units.** CEDA commodity ids, the arrivals unit and market spellings
  are UNVERIFIED (README, "Things that are UNVERIFIED").
* **Not modelled.** Water budget per well and pump, pests and disease, credit costs,
  discounting of multi-year cash flows.

---

## 7. How to verify each layer yourself

Run these from the repository root (`uv run` in front if you use uv).

| layer | command | what to look at |
|---|---|---|
| everything, offline | `make test` | all tests pass (fixtures, fake clients, synthetic data) |
| CEDA plan + ETA | `farm ingest --dry-run` | request count per endpoint, ETA with 4 workers vs serial, sample POST bodies |
| CEDA smoke test | `farm ingest -c onion --start 2024-01-01 --no-monthly --no-weather` | progress bar; `data/raw/ceda/last_ingest.json` (rows per chunk, `capped_chunks`, `failed`) |
| CEDA resume | press Ctrl-C during a fetch, re-run the same command | `"interrupted": true`, then only the missing requests are fetched |
| weather history | `farm ingest --source weather --dry-run`, then without `--dry-run` | the archive URLs; `data/parquet/weather/monthly.parquet` (e.g. `duckdb -c "select point, max(month), avg(rain_mm)*12 from 'data/parquet/weather/monthly.parquet' group by 1"` should give roughly 700-900 mm/yr for the Tamil Nadu points) |
| database | `farm build-db`; `duckdb data/karur.duckdb "select source, count(*), min(date), max(date) from prices group by 1"` | sources, date range; no weather rows in `prices` |
| onion varieties | `duckdb data/karur.duckdb "select distinct variety, source from prices where commodity='onion'"` | whether small-onion rows exist yet |
| seasonality | `farm seasonality -c onion -c tomato` | peak/trough months vs what traders tell you |
| harvest distribution | `farm harvest-dist --crop tomato --month 6` | per-year harvest prices, breakeven, `price_model` |
| backtest | `farm backtest`; open `reports/forecast_backtest.md` | per-crop MAPE / coverage / skill, the verdicts, and the "Weather features" section (verdict, tables) |
| no-weather run | `farm backtest --no-weather` | selection without the weather block; the comparison table is the same |
| outlook lookup | `python -c "from farm.forecast.outlook import *; o=load_outlooks(__import__('pathlib').Path('config/outlook.yaml')); print(outlook_at(o,'2024-11-15'))"` | the outlook in force on a date |
| forecast | `farm forecast --crop tomato` | STALENESS line, model per horizon |
| plan | `farm simulate --restarts 5`; `farm simulate --calendar config/example_calendar.csv` | crop mix, p10, P(loss); your own plan scored the same way |
| full pipeline | `farm refresh --skip-ingest` then `farm status` | every step `ok`, warnings |
| UI | `farm ui` | Overview rain line; Weather page (works offline with a cached forecast) |
