# karur-farm

Crop selection and mandi-price analysis for a ~10-acre farm at **10.6467°N, 77.8287°E**
(SW of Karur, Tamil Nadu, near the Dindigul border; TNAU Western Zone, semi-arid,
NE-monsoon dominated). The farm has 2 open wells (12.5 HP and 7.5 HP motors) and 1 borewell (5 HP),
~30 plots of ~0.3 acre, mostly red soil with some waterlogging-prone clay, flood irrigation
today and drip planned.

## The decision problem

The goal is **not** to predict one price. It is to choose a **staggered planting calendar**
(which crop goes on which plot, and when) that maximises expected profit while keeping a bad
year survivable.

1. For each crop and planting date, look at what the mandi price actually was during that
   crop's **harvest window** in each past year. That gives a distribution (p10 to p90), not a
   point forecast. See `farm harvest-dist`.
2. Combine that with yield and cost per acre to get a margin distribution per planting.
3. Assign crops to plots across a 12-month horizon. Respect soil, a cap on any one crop,
   staggered plantings of the same crop, and a labour cap. Then bootstrap the whole calendar
   against historical years to get the expected margin, the p10 (1-in-10 bad year), P(loss)
   and the max cash drawdown. See `farm simulate`.

Staggering is the main lever. Spreading plantings of the same crop over several weeks
spreads harvests over several price windows, which cuts the variance of the outcome without
needing a forecast.

**Forecasting and accuracy.** `farm backtest` measures four monthly forecasting models
(climatology, seasonal-naive, gradient-boosted quantiles, ridge) on past data and keeps a
learned model only where it beat the simple baselines by a margin. `farm forecast` gives
q10/q50/q90 prices 1-9 months ahead with a loud staleness label. Read
**[docs/accuracy.md](docs/accuracy.md)** for what "accurate" can and cannot mean here. In
short, CEDA lags ~13 months, so today every planting month is beyond the tested horizon
until you load recent Agmarknet CSVs.

**Weather.** Daily rain, temperature and ET0 since 1990 (ERA5 via Open-Meteo) for the farm,
the five core districts and Nashik become forecast features (rain anomalies, the last NE/SW
monsoon, the IMD seasonal outlook as issued), and the backtest reports whether they
helped. The UI has a 16-day forecast with a rule-based field advisory.

**How it all fits together:** [docs/architecture.md](docs/architecture.md) (every layer,
file, feature, model, constraint and known weakness, written from the code).

## Quickstart

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/).

### Web app (start here)

```bash
make setup-web      # uv sync --extra web: fastapi + uvicorn (the built UI is committed - no Node needed)
make synth          # optional, offline: SYNTHETIC data so every page has something to show
make serve          # = uv run --extra web farm serve  ->  http://localhost:8787 (opens your browser)
```

`farm serve [--port 8787] [--host 127.0.0.1] [--no-browser]` runs a local FastAPI server that
serves the React app and a JSON API over the same pipeline functions the CLI uses. Pages are grouped as Decide (Today, Plan, Harvest window), Understand (Prices, Forecast, Weather, Crops) and Maintain (Data, Jobs, Plots, Settings), plus Help; on a phone (390 px) the sidebar becomes a bottom tab bar (Today / Plan / Prices / More). Every CLI
command is reachable from the UI, and every control has an (i) explaining what it does:

| page | what it is for |
|---|---|
| Today (home) | freshness strip (SYNTHETIC in red or real data, newest price and its age, last refresh) with one *Update* button (quick refresh if prices were last fetched > 20 h ago, else re-model; confirmed with the dry-run request count); **What should I plant next?** for the next 3 planting months, top 5 crops for red and for clay plots with planting window, expected margin per plot and per acre, p10, chance of loss, the reason, the price model and a *placeholder costs* flag, with a chance-of-loss filter; the plan's next 90 days; *Needs your attention* with a fix button per item; 7-day weather and this season's rain |
| Data | *Last refresh* (each step's time and note; refresh quick / full / re-model only), coverage matrix (commodity x district: date range, rows), sources, cache sizes, the CEDA ingest (profile, workers, rate, cancel), Agmarknet 2.0 CSV upload with export instructions, why the archive lags ~13 months |
| Crops | searchable catalog (English / Tamil / aliases), filters, a drawer with sources vs PLACEHOLDERS and an in-place cost/yield editor for `config/crops.yaml` (comments kept, change log in `config/crops_changes.jsonl`) |
| Prices | multi-crop, multi-district, daily/monthly/long history, min-max band, arrivals, seasonal index, year-over-year; manual-annual and scenario crops show their tables |
| Harvest window | crop, planting date, irrigation, method; histogram with p10/median/p90 and breakeven, the per-year evidence, margins per acre and per plot, live yield/cost overrides, which model produced it |
| Forecast | history + q10-q90 fan, staleness banner, backtest grid (model x horizon: skill, MAPE, coverage, origins) with the chosen cells, the selection evidence, the weather on/off comparison, re-run buttons |
| Plan | Gantt by plot with the labour load, every `farm simulate` constraint, re-run as a job, CSV downloads, score an uploaded calendar, compare the last two runs |
| Plots | editable `config/plots.yaml` with a schematic map coloured by soil or planned crop |
| Weather | 16-day forecast, rule-based advisory with the rules stated, 90 days of rain vs normal, season anomalies |
| Jobs | background jobs (one at a time), live logs, cancel, every command with its defaults |
| Settings | `config/forecast.yaml` (use_weather, margin, min_origins, horizons) and the `defaults:` block of crops.yaml, validated |
| Help | README, docs/architecture.md, docs/accuracy.md and a plain-English glossary |

Long commands run as background jobs (`POST /api/jobs`), one at a time; logs stream live and
Cancel stops a CEDA ingest like Ctrl-C (the cache stays consistent). The API is documented at
`http://localhost:8787/api/docs-ui`. Developing the UI needs Node 18+: `make web-dev` (Vite on
:5173 with hot reload, API on :8787), `make web-build` rebuilds `farm/web/static/` (commit it).
The Streamlit app (`farm ui`, "Legacy Streamlit UI" below) still works.

### CLI

```bash
make setup          # uv sync: creates .venv, installs deps + pytest
make test           # unit tests (offline, fixture-based)

# --- on a machine that can reach agmarknet.ceda.ashoka.edu.in (your Mac) ---
uv run farm ingest --dry-run           # 1. print the CEDA request plan + sample POST bodies
uv run farm ingest -c onion --start 2024-01-01 --no-monthly   # 2. small smoke test; check row counts
make ingest                            # 3. full CEDA pull from 2015 (+ monthly from 2006) + weather; cached, resumable
# 4. fill the last ~13 months by hand from Agmarknet 2.0 (captcha, see below):
uv run farm ingest --from-csv ~/Downloads/agmarknet_export.csv --state TN

make analyze        # build-db -> seasonality -> harvest-dist --all -> simulate -> report
open reports/latest.md
```

After the first full pull, one command keeps everything current (see "Refresh workflow"):

```bash
make refresh-quick      # incremental CEDA ingest (quick profile) + rebuild every model and report
make status             # what ran, when, row counts, latest data date, warnings
make serve              # web app at http://localhost:8787 (Today has the same Update button)
```

### Offline / development (synthetic data)

```bash
make synth          # farm dev-synth: 10 years of SYNTHETIC daily prices
make analyze        # or: uv run farm refresh --skip-ingest
```

Synthetic data is written to `data/parquet/synthetic/` with `source = "synthetic"`. Every CLI
command prints a red SYNTHETIC DATA banner, and the report and charts are labelled. By
default, `farm build-db` **only includes synthetic data when no real data exists**
(`--include-synthetic auto|yes|no`). Once you ingest real data, synthetic rows drop out
automatically. Delete `data/parquet/synthetic/` to be sure.

### CLI

| command | what it does |
|---|---|
| `farm ingest` (= `--source ceda`) | Pull daily district prices + arrivals from the CEDA mirror into `data/raw/ceda/` (raw JSON cache), then write `data/parquet/ceda/<commodity>.parquet`; monthly state-level history from 2006 goes to `data/parquet_long/ceda_monthly/`. Requests run on `--workers 4` threads under one global `--rate 6` requests/second token bucket, with a progress bar (requests, rows, ETA); Ctrl-C stops cleanly and the next run resumes from the cache. Also refreshes the weather history (`--no-weather` to skip). Options: `--start/--end`, `-c onion`, `--workers`, `--rate`, `--sleep` (DEPRECATED alias: rate = 1/sleep), `--no-arrivals`, `--no-monthly`, `--parse-only` (re-parse the cache with no network), `--dry-run` (print the request plan and the ETA). |
| `farm ingest --source weather` | Only the weather history: Open-Meteo archive (ERA5) daily rain, tmax, tmin, ET0 from 1990 for every point in `config/weather_points.yaml`, in decade chunks cached under `data/raw/weather/`; writes `data/parquet/weather/<point>.parquet` and `monthly.parquet` (rain, rainy days, tmax, ET0, 1991-2020 normals, anomalies). ~35 requests the first time. |
| `farm ingest --source agmarknet` | Prints why the agmarknet.gov.in scraper no longer works (Agmarknet 2.0 captcha) and the manual CSV path. The old scraper code is kept as legacy. |
| `farm ingest --from-csv f.csv [--state TN] [--format auto\|agmarknet\|ceda]` | Import a file you downloaded by hand: the Agmarknet 2.0 export (including the `.xls` that is really an HTML table) or a CEDA extract. Writes to `data/parquet/csv_import/`. |
| `farm dev-synth` | Write SYNTHETIC prices and SYNTHETIC weather (`data/parquet/synthetic/weather/`). Vegetable prices are coupled to weak synthetic NE monsoons by an **invented** rule so the weather features have something to find. |
| `farm build-db` | Build `data/karur.duckdb`: table `prices` (CEDA + CSV imports, deduplicated; per-market CSV rows replace CEDA district averages for the same date/district/commodity) and, if present, `prices_monthly` (long history). |
| `farm seasonality` | Monthly seasonal index and YoY volatility. Writes `reports/seasonality*.csv` and `seasonality.png`. |
| `farm harvest-dist --crop small_onion --month 10` / `--all` | Harvest-window price distribution and % of years below breakeven. |
| `farm simulate [--start 2027-06-01 --labour-cap 3 --max-share 0.4 --min-gap-days 14 --risk-aversion 0.5]` | Optimise the calendar. Writes `reports/plan.csv`, `plan_summary.json` and `calendar.png`. `--calendar my.csv` (columns `plot,crop,plant`) evaluates your own plan instead (see `config/example_calendar.csv`). |
| `farm crops [--tier A] [--category flower] [--multi-year/--sub-annual] [--sources] [--markdown]` | Print the crop catalog. |
| `farm simulate --include-multi-year [--max-multi-year-share 0.2]` | Let the optimiser plant multi-year crops (excluded by default). |
| `farm backtest [--margin 0.05 --min-origins 24 --max-train-rows 60000 --max-folds N] [--no-weather] [--no-compare]` | Rolling-origin backtest of the forecast models + automatic, conservative model selection. Writes `reports/forecast_backtest.{parquet,md}`, `forecast_selection.json` and `forecast_weather_comparison.parquet`. The learned models are fitted with and without the weather features on the same rows, and the report shows both side by side; `--no-weather` makes the no-weather set the one used for selection (default: `config/forecast.yaml` `forecast.use_weather: true`). `--margin`/`--min-origins` default to `config/forecast.yaml` (0.05 / 24), which also sets the scored `horizons`. See [docs/accuracy.md](docs/accuracy.md). |
| `farm forecast [--crop X] [--origin YYYY-MM]` | q10/q50/q90 price for every crop x scope (each local district, the local basket, `state:TN`) x horizon 1-9 from the origin, with the model the backtest chose and a STALENESS label. Writes `reports/forecast_latest.{parquet,md}`. |
| `farm harvest-dist/simulate/refresh --method empirical\|forecast\|blend` | Harvest price model (default `blend` = 50/50 forecast + history). The forecast is used only where the harvest month is within the tested 1-9 months of the origin and a non-climatology model was chosen; otherwise history only (and the output says why). |
| `farm report` | Write `reports/latest.md`. |
| `farm refresh [--skip-ingest] [--skip-backtest] [--method blend] [--profile quick\|full] [--full] [--yes] [--workers 4 --rate 6] [--no-weather-ingest]` | Rebuild everything in order: incremental ingest (CEDA + weather), build-db, seasonality, backtest, forecast, harvest-dist `--all`, simulate, report. Takes every `farm simulate` flag (`--start`, `--labour-cap`, `--include-multi-year`, ...). Writes `reports/refresh_status.json`. See "Refresh workflow". |
| `farm status [--json]` | Print `reports/refresh_status.json`: steps, timings, row counts, data source, latest data date, warnings. |
| `farm serve [--port 8787] [--host 127.0.0.1] [--no-browser]` | Launch the web app (needs `uv sync --extra web`). See "Web app". |
| `farm ui [--port 8501] [--headless]` | LEGACY: the Streamlit UI (needs `uv sync --extra ui`). See "Legacy Streamlit UI". |

## Refresh workflow

`farm refresh` runs the whole pipeline with a banner and timing per step (`make refresh` = `--profile full`, `make refresh-quick` = `--profile quick`):

| # | step | notes |
|---|---|---|
| 1 | ingest | CEDA, **incremental**: cached chunks are reused; every chunk that ends within `--recent-days` (default 400) of today is fetched again if its cache file is more than 20 h old; `--full` ignores the cache. Concurrent (`--workers 4`, `--rate 6` req/s global). Then the **weather** history (both profiles): closed decade chunks are reused and only the current-year chunk is fetched again (when older than 20 h); a weather failure is a warning, never fatal (`--no-weather-ingest` skips it). `--skip-ingest` skips both. |
| 2 | build-db | `--include-synthetic auto\|yes\|no` as in `farm build-db` |
| 3 | seasonality | all commodities |
| 4 | backtest | rolling-origin forecast backtest + model selection (~30 s on the synthetic data; the slowest modelling step). `--skip-backtest` reuses the last `reports/forecast_selection.json` |
| 5 | forecast | `reports/forecast_latest.*`; its STALENESS line is added to the warnings |
| 6 | harvest-dist | every enabled crop x planting month (`--include-multi-year` adds multi-year crops), `--method` |
| 7 | simulate | same flags and defaults as `farm simulate` (incl. `--method`) |
| 8 | report | `reports/latest.md` (with a "Forecasting" section) |

**Why 400 days and not "the latest chunk".** Chunks are calendar years. CEDA lags ~13 months,
so on 2026-12-09 the 2026 chunk is still empty and it is the *2025* chunk that CEDA keeps
filling in. Re-fetching everything that ends within 400 days covers both (about 2 of 12
yearly chunks per series, plus the open 5-year monthly chunk). Raise `--recent-days` if the
lag grows.

**Ingest profiles** (`--profile`, default `quick`):

* `quick` (~4,000 requests, ~13 min the first time with 4 workers at <= 6 req/s - it was
  ~50 min serially - and a few hundred afterwards): daily
  **prices only** for Karur, Dindigul, Tiruppur, Tiruchirappalli and Coimbatore x the tier A
  and B mandi-priced crops, Nashik onion, and the state-level **monthly** history (prices)
  for every crop.
* `full` (~17,500 requests, ~1 h with the defaults; ~3.6 h serially): everything `farm ingest` plans
  (13 districts, arrivals, supplementary series). It prints the request count and ETA and
  asks before starting unless `--yes`.

Both profiles share the raw cache. Each `data/parquet/ceda/<commodity>.parquet` is
rebuilt from **every** cached chunk, so a quick refresh does not drop districts that an
earlier full ingest fetched.

**Concurrency and politeness.** Every live request takes a token from ONE bucket shared by
all workers, so `--rate` is the hard ceiling on what CEDA sees, whatever `--workers` is;
`--workers` only hides network latency. The dry-run ETA assumes ~0.8 s per request, so 4
workers can do ~5 req/s and the 6 req/s cap is not binding. Each request retries 4 times
with exponential backoff (3, 6, 12, 24 s), also on HTTP 429. If CEDA starts answering 429
or 5xx, lower `--rate` (e.g. `--rate 2`). Cache files are written atomically (temp file +
rename), Parquet is written only after every fetch finished, and Ctrl-C (exit code 130)
records `"interrupted": true` in `data/raw/ceda/last_ingest.json`; re-run the same command
to resume. `--sleep S` still works but is deprecated (it sets `--rate 1/S`).

**No network.** Before fetching, `farm refresh` makes one request to the CEDA host. If it
cannot connect, the ingest step is marked `error`, the rest of the pipeline rebuilds the
model from the data already on disk, and the command exits with code 2 (0 = OK, 1 = a
modelling step failed). Use `--skip-ingest` on an offline machine or to re-model only.

**`reports/refresh_status.json`** holds, per step, the start/end timestamps, seconds, status
(`ok`/`skipped`/`error`) and details (request counts, rows, plan metrics), plus the data
source (`synthetic`/`real`/`mixed`), latest data date, row counts per source, the price
`method` and which forecast models were used (`forecast`: origin, lag, how many harvest-dist
rows and planting options actually used the forecast), and warnings
(synthetic data, ingest failures, capped chunks, stale data, an unmet `--min-p10`).
`farm status` prints it.

## Legacy Streamlit UI

The web app (`farm serve`, see "Web app") is the primary UI. The original Streamlit app is
kept and still works:

```bash
uv sync --extra ui      # once: streamlit + plotly (optional dependency group)
uv run farm ui          # or: make ui  ->  http://localhost:8501
```

The UI runs locally on the same DuckDB and reports, and works with the synthetic data out of
the box. Pages (sidebar):

1. **Overview**: data source banner (a large red SYNTHETIC warning when applicable), a
   one-line current-season rain anomaly at the farm point (e.g. "NE monsoon 01 Oct - 07 Dec:
   312 mm vs normal 400 mm, 22% below normal"), the last
   refresh status and warnings, buttons for *Run refresh (skip ingest)* and *Run refresh (quick
   ingest)* (the same code as `farm refresh`, with the log shown), and the recommended
   calendar's expected margin, p10, P(loss) and crop mix.
2. **Crop catalog**: filterable table (tier, category, multi-year, price source, soil, water,
   labour, market channel). Select a row to see its YAML entry and which fields are sourced
   and which are PLACEHOLDERS.
3. **Prices**: pick any of the 62 crops. The selector lists every crop as
   "English / Tamil (key) · aliases", so typing `padd`, `nel`, `senganthal` or
   `chinna vengayam` finds it. Mandi-priced crops: modal price by district, daily or monthly
   (and the state-level long history if it has been ingested), with a min..max band,
   arrivals, the seasonal index, a year-over-year table and the price floor where one
   exists. A mandi crop with no rows yet shows "no rows yet - run refresh". Manual-priced
   crops (gloriosa, sugarcane) show their annual series in Rs/kg and Rs/quintal with the
   sources. Scenario crops show their (placeholder) scenario table.
4. **Harvest window**: crop, planting date, flood/drip and price method. Shows the
   harvest-price distribution with the breakeven line, p10/median/p90, **which method/model
   produced it** (e.g. `empirical (beyond tested range: h=14 > 9)`) and the expected margin
   per acre and per 0.3-acre plot. Override yield and cost in the sidebar; the margins
   recompute immediately.
5. **Forecast**: crop and scope; 3 years of history plus the q10-q90 fan for the 9 months
   after the origin; the staleness banner; the crop's backtest table (model x horizon ->
   skill, MAPE, coverage; `*` = chosen model) and its verdict.
6. **Weather**: the Open-Meteo 16-day forecast for the farm point, fetched when the page
   opens and cached for 3 hours (offline: the last cached forecast, labelled stale, or a
   clear message). Chart of daily rain (with probability), ET0 and tmax/tmin, and a
   **rule-based field advisory, labelled as simple rules**: >= 20 mm in the next 3 days ->
   hold transplanting/sowing and spraying; >= 5 dry days with ET0 > 5 mm/day -> irrigation
   likely needed, with the ET0-minus-rain deficit in mm; tmax >= 38 deg C -> heat stress for
   tomato/chilli flowering; max wind >= 25 km/h -> spray drift. Below: the last 90 days of
   rain at the farm point vs the 1991-2020 normal (daily bars, cumulative actual vs normal,
   deficit/surplus) and the monthly anomaly for 24 months. Thresholds are in
   `farm/ui/helpers.py` (`ADVISORY_RULES`).
7. **Planting calendar**: Gantt chart (plot x time, coloured by crop) with the labour load
   beneath, the plot -> crop -> dates -> margin table, a form to re-run the optimiser
   (max share, labour cap, multi-year, stagger days, risk aversion, restarts), CSV downloads,
   and an upload box to score your own `--calendar` CSV. A re-run plan is not saved until you
   click *Save as current plan*.
8. **Plots**: editable `config/plots.yaml` (id, acres, soil, water source, notes) with Save.
   The header comment and `water_sources` are kept; comments between plot lines are not.

## Crop catalog

`config/crops.yaml` lists **62 crops** that can realistically be grown on this farm
(Aravakurichi taluk, Karur, on the Vedasandur/Dharapuram border; TNAU Western Zone;
red sandy loam + some clay; assured well water). Print it with `farm crops`
(`--tier A`, `--category flower`, `--multi-year/--sub-annual`, `--sources`, `--markdown`).

**Tiers**

* **A - regional specialty with a proven local market channel.** The crops this belt is
  known for, where a buyer already exists within ~50 km: small onion, tomato and brinjal
  (Oddanchatram/Dindigul vegetable markets), drumstick (Aravakurichi/Oddanchatram are
  India's main moringa markets), turmeric (Erode), glory lily (Mulanur-Dharapuram-
  Oddanchatram-Aravakurichi is the national seed belt), chewing tobacco (Vedasandur) and
  coconut (Kangeyam/Vellakoil/Pollachi).
* **B - well-suited agronomically, ordinary market.** Fits the soil, water and season;
  sells through a normal mandi or trader.
* **C - marginal**, with a one-line reason (`tier_reason`): e.g. paddy (water-hungry, clay
  plots only), sugarcane (12-month cycles at FRP), horse gram (a rainfed catch crop),
  castor, sweet potato, aonla, tamarind, pomegranate, coleus, elephant foot yam.

**Multi-year crops** (`multi_year: true`: jasmine, gloriosa, betel vine, coconut, banana,
papaya, guava, mango, ... and moringa as annual + 2 ratoons) are in the catalog but
**excluded by default**. `farm simulate --include-multi-year` lets the optimiser plant them,
capped at 20% of the acreage (`--max-multi-year-share`, or `max_multi_year_share` in
crops.yaml). They occupy the plot for `crop_life_years`, pay the establishment cost at
planting plus a recurring cost every year, and earn a harvest each year from
`years_to_first_harvest` (scaled by `yield_ramp`).

**Price sources** (`price_source`)

| source | used for | model |
|---|---|---|
| `agmarknet` | crops with a daily mandi series (CEDA mirror / Agmarknet CSV) | empirical bootstrap over historical years (as before); multi-year crops use the yearly median over `harvest_months` with a block bootstrap |
| `manual_annual` | gloriosa (seed), sugarcane (FRP) | `data/manual/<crop>.csv` with columns `year, price_rs_per_kg, source_url, note` (**Rs per kg**, converted to Rs/quintal internally; several rows per year are averaged). Bootstrap over the years we have, times a mean-preserving log-normal jitter (`manual_price_jitter_sigma`, default 0.25) because the years are sparse. `manual_recent_years: N` keeps only the latest N years (used for the trending FRP) |
| `scenario` | chewing tobacco, betel vine, coleus, napier fodder, coconut, elephant foot yam | a `scenarios:` table in crops.yaml: `name, probability, price, yield_multiplier`, price in `scenario_price_unit` (kg, quintal or nos). **All scenario prices are PLACEHOLDERS** |

**Price floors** (`price_floor_source: manual_annual:<file>`, any crop): a per-season
minimum applied to every price draw (mandi, manual or forecast). Paddy uses
`data/manual/paddy_msp.csv`: the central MSP for common paddy 2015-2026 plus the Tamil Nadu
procurement incentive where found (2026-27: 2,441 + 159 = Rs 2,600/quintal), with source
URLs. Its mandi series stays the price model. With no mandi rows at all (a quick-profile
ingest skips tier C daily series), paddy is priced at the floor. Sugarcane uses its FRP
file as a floor, so the jittered FRP draws never fall below the legal minimum. Future
seasons reuse the latest year in the file.

**Aliases** (`aliases:` in crops.yaml): Tamil transliterations and trade names (e.g.
gloriosa: senganthal, kanvali kizhangu, glory lily, flame lily) used by the UI search.

**What is sourced vs placeholder.** Each crop has a `sources:` map from field to URL.
Durations, seasons and yields mostly come from the TNAU/TN Horticulture Crop Production
Guide 2020 and TNAU "season & varieties" pages; costs for maize, sorghum, the pulses,
groundnut, sesame, cotton, paddy and sugarcane come from TNAU's cost-of-cultivation pages
(CCPC 2020-21 state averages of operational cost); gloriosa from a 2025 cost-return study
of Oddanchatram growers and 2022/2026 news reports. **Everything without a `sources:`
entry is a placeholder**, including most vegetable cost breakdowns, all scenario prices,
and the drip yields. TNAU yields are research/recommended-practice potentials, so treat
them as upper bounds.

| crop | name | tamil | tier | category | duration | multi_year | price_source |
| --- | --- | --- | --- | --- | --- | --- | --- |
| chewing_tobacco | Chewing tobacco (cured leaf) | புகையிலை | A | commercial | 150 d |  | scenario |
| gloriosa | Gloriosa superba / glory lily (seed) | கண்வலிக் கிழங்கு (செங்காந்தள்) | A | medicinal | 4 y (1st harvest 0.6 y) | yes | manual_annual |
| coconut | Coconut | தென்னை | A | plantation | 30 y (1st harvest 5 y) | yes | scenario |
| turmeric | Turmeric (cured) | மஞ்சள் | A | spice | 260 d |  | agmarknet |
| brinjal | Brinjal | கத்தரி | A | vegetable | 150 d |  | agmarknet |
| moringa_annual | Moringa / drumstick (annual PKM-1, one season) | முருங்கை (செடி முருங்கை) | A | vegetable | 270 d |  | agmarknet |
| moringa_ratoon | Moringa PKM-1 annual sowing + 2 ratoons (3-year) | முருங்கை (மறுதாம்பு) | A | vegetable | 3 y (1st harvest 0.45 y) | yes | agmarknet |
| small_onion | Small onion (aggregatum) | சின்ன வெங்காயம் | A | vegetable | 80 d |  | agmarknet |
| tomato | Tomato | தக்காளி | A | vegetable | 115 d |  | agmarknet |
| cotton | Cotton (seed cotton / kapas) | பருத்தி | B | commercial | 155 d |  | agmarknet |
| maize | Maize (grain) | மக்காச்சோளம் | B | field | 110 d |  | agmarknet |
| pearl_millet | Pearl millet / cumbu | கம்பு | B | field | 85 d |  | agmarknet |
| sorghum | Sorghum / cholam (grain) | சோளம் | B | field | 105 d |  | agmarknet |
| chrysanthemum | Chrysanthemum (loose flower) | சாமந்தி | B | flower | 210 d |  | agmarknet |
| crossandra | Crossandra (kanakambaram) | கனகாம்பரம் | B | flower | 3 y (1st harvest 0.25 y) | yes | agmarknet |
| jasmine | Jasmine (malligai) | மல்லிகை | B | flower | 12 y (1st harvest 0.75 y) | yes | agmarknet |
| marigold | Marigold (loose flower) | செண்டுமல்லி | B | flower | 135 d |  | agmarknet |
| tuberose | Tuberose (sampangi) | சம்பங்கி | B | flower | 2.75 y (1st harvest 0.3 y) | yes | agmarknet |
| fodder_napier | Cumbu-Napier hybrid grass CO (BN) 5 / CO (CN) 4 (fodder) | கம்பு நேப்பியர் புல் | B | fodder | 3 y (1st harvest 0.2 y) | yes | scenario |
| acid_lime | Acid lime | எலுமிச்சை | B | fruit | 20 y (1st harvest 3.5 y) | yes | agmarknet |
| banana | Banana (Poovan/Rasthali, main + 1 ratoon) | வாழை | B | fruit | 2.3 y (1st harvest 1.15 y) | yes | agmarknet |
| guava | Guava | கொய்யா | B | fruit | 20 y (1st harvest 2.5 y) | yes | agmarknet |
| mango | Mango (grafted) | மா | B | fruit | 30 y (1st harvest 4 y) | yes | agmarknet |
| papaya | Papaya | பப்பாளி | B | fruit | 2.25 y (1st harvest 0.75 y) | yes | agmarknet |
| sapota | Sapota (chikoo) | சப்போட்டா | B | fruit | 30 y (1st harvest 3 y) | yes | agmarknet |
| groundnut | Groundnut (pods) | நிலக்கடலை | B | oilseed | 105 d |  | agmarknet |
| sesame | Sesame (gingelly) | எள் | B | oilseed | 85 d |  | agmarknet |
| sunflower | Sunflower | சூரியகாந்தி | B | oilseed | 95 d |  | agmarknet |
| betel_vine | Betel vine (vetrilai) | வெற்றிலை | B | plantation | 2.5 y (1st harvest 0.4 y) | yes | scenario |
| black_gram | Black gram (urad) | உளுந்து | B | pulse | 70 d |  | agmarknet |
| cowpea_grain | Cowpea (grain / thattai payaru) | தட்டைப்பயறு | B | pulse | 75 d |  | agmarknet |
| green_gram | Green gram (moong) | பாசிப்பயறு | B | pulse | 65 d |  | agmarknet |
| red_gram | Red gram (tur / pigeon pea) | துவரை | B | pulse | 125 d |  | agmarknet |
| dry_chilli | Chilli (dry) | மிளகாய் வற்றல் | B | spice | 180 d |  | agmarknet |
| amaranthus | Greens (amaranthus / keerai) | கீரை (முளைக்கீரை) | B | vegetable | 30 d |  | agmarknet |
| ash_gourd | Ash gourd | வெண்பூசணி | B | vegetable | 135 d |  | agmarknet |
| bhindi | Bhindi (okra) | வெண்டை | B | vegetable | 100 d |  | agmarknet |
| bitter_gourd | Bitter gourd | பாகற்காய் | B | vegetable | 140 d |  | agmarknet |
| bottle_gourd | Bottle gourd | சுரைக்காய் | B | vegetable | 135 d |  | agmarknet |
| cluster_beans | Cluster beans | கொத்தவரை | B | vegetable | 90 d |  | agmarknet |
| coriander | Coriander (leaves) | கொத்தமல்லி | B | vegetable | 45 d |  | agmarknet |
| cowpea_veg | Cowpea (vegetable pods) | காராமணி | B | vegetable | 85 d |  | agmarknet |
| cucumber | Cucumber | வெள்ளரி | B | vegetable | 85 d |  | agmarknet |
| curry_leaf | Curry leaf | கறிவேப்பிலை | B | vegetable | 10 y (1st harvest 0.9 y) | yes | agmarknet |
| green_chilli | Green chilli | பச்சை மிளகாய் | B | vegetable | 165 d |  | agmarknet |
| lablab | Lablab / field bean (avarai, bush type) | அவரை | B | vegetable | 90 d |  | agmarknet |
| muskmelon | Muskmelon | முலாம்பழம் | B | vegetable | 120 d |  | agmarknet |
| pumpkin | Pumpkin (red/parangi) | பரங்கிக்காய் | B | vegetable | 140 d |  | agmarknet |
| ridge_gourd | Ridge gourd | பீர்க்கங்காய் | B | vegetable | 125 d |  | agmarknet |
| snake_gourd | Snake gourd | புடலங்காய் | B | vegetable | 140 d |  | agmarknet |
| tapioca | Tapioca (cassava) | மரவள்ளிக் கிழங்கு | B | vegetable | 300 d |  | agmarknet |
| watermelon | Watermelon | தர்பூசணி | B | vegetable | 100 d |  | agmarknet |
| sugarcane | Sugarcane (plant + 2 ratoons) | கரும்பு | C | commercial | 3 y (1st harvest 1 y) | yes | manual_annual |
| paddy | Paddy (rice) | நெல் | C | field | 135 d |  | agmarknet |
| aonla | Aonla / amla (Indian gooseberry) | நெல்லி | C | fruit | 30 y (1st harvest 4 y) | yes | agmarknet |
| pomegranate | Pomegranate | மாதுளை | C | fruit | 15 y (1st harvest 2.5 y) | yes | agmarknet |
| tamarind | Tamarind (grafted) | புளி | C | fruit | 40 y (1st harvest 5 y) | yes | agmarknet |
| coleus | Coleus forskohlii (medicinal root) | மருந்துக் கூர்க்கன் | C | medicinal | 180 d |  | scenario |
| castor | Castor | ஆமணக்கு | C | oilseed | 155 d |  | agmarknet |
| horse_gram | Horse gram (kollu) | கொள்ளு | C | pulse | 105 d |  | agmarknet |
| elephant_foot_yam | Elephant foot yam (senai) | சேனைக் கிழங்கு | C | vegetable | 240 d |  | scenario |
| sweet_potato | Sweet potato | சர்க்கரைவள்ளிக் கிழங்கு | C | vegetable | 115 d |  | agmarknet |

### Talk to neighbours and traders before planting

The model cannot see these markets; a conversation is worth more than the simulation:

* **Gloriosa (glory lily).** Seed is sold once a year through intermediaries to colchicine
  extraction/export firms; the price went 650 -> 4,000 -> ~1,200 -> 7,000 Rs/kg within a
  decade (`data/manual/gloriosa.csv`). Establishment is ~4.5 lakh/acre (tubers alone
  ~3.9 lakh in 2026), and flowers need daily hand-pollination. **Every part of the plant is
  poisonous (colchicine)** - keep children and livestock away. Talk to the Tamil Nadu
  Gloriosa Superba Growers Association (Mulanur) and at least two buyers.
* **Chewing tobacco.** Legal to grow, but sold only to licensed traders, taxed heavily,
  and Tamil Nadu bans gutka/flavoured chewing products, so demand depends on
  out-of-state trade. There is no usable public price series (scenario placeholders
  only). Ask Vedasandur traders and the ICAR-CTRI Research Station, Vedasandur. The owner
  may prefer to set `enabled: false` on ethical grounds.
* **Betel vine.** Needs live standards planted months ahead, shade, near-daily water and
  labour; sold to a small circle of leaf traders. Talk to Karur betel growers/traders.
* **Moringa contract buyers.** Pods for export and leaf powder are bought on contract
  around Aravakurichi/Oddanchatram; a contract changes the price model completely
  compared with the mandi series.
* Also: coleus (contract only), napier fodder (only with a dairy outlet), sugarcane (mill
  registration with EID Parry Pugalur).

## Layout

```
config/
  ceda_ids.yaml        CEDA state/district/commodity IDs used by the primary ingest (UNVERIFIED)
  weather_points.yaml  farm + district centroids + Nashik for the weather history; district -> point map
  outlook.yaml         IMD seasonal monsoon outlooks AS ISSUED, 2016-2026, with source URLs
  forecast.yaml        forecast.use_weather switch + the backtest selection rule (margin, min_origins, horizons)
  agmarknet_ids.yaml   Agmarknet commodity IDs + labels, used to map CSV exports (UNVERIFIED)
  markets.yaml         target mandis + name aliases + benchmark onion markets
  crops.yaml           62-crop catalog: agronomy, costs, tiers, price sources (mostly PLACEHOLDERS)
  plots.yaml           30 plots (22 red / 8 clay PLACEHOLDER layout)
farm/
  cli.py               typer entrypoint `farm`
  config.py schema.py db.py
  ingest/ceda.py       PRIMARY: CEDA JSON API client, year chunks, cache, 500-row split, normaliser,
                       thread pool + global token-bucket rate limit, atomic cache writes
  ingest/weather.py    Open-Meteo archive (ERA5) history + monthly anomalies; 16-day forecast
  ingest/agmarknet.py  HTML-grid parser (used by --from-csv) + LEGACY non-functional scraper
  ingest/csv_import.py Agmarknet 2.0 export / CEDA CSV importer
  ingest/synth.py      synthetic prices + weather generator (dev only; invented weather coupling)
  analysis/seasonality.py harvest_dist.py simulate.py report.py
  forecast/            monthly forecasting: series.py (panel), features.py (ALL features, incl.
                       weather), outlook.py (IMD outlook lookup),
                       models.py, backtest.py (rolling origin + selection), predict.py
                       (`farm forecast`, staleness), integrate.py (blend into harvest-dist/simulate)
  pipeline.py          `farm refresh` steps + reports/refresh_status.json
  web/                 the web app backend (`farm serve`): app.py (FastAPI routes), services.py (data
                       for each page), commands.py (CLI commands as jobs), jobs.py (one-at-a-time
                       runner, SSE logs, cancel), yaml_edit.py (comment-preserving config edits),
                       static/ (the BUILT React app, committed)
  ui/app.py            LEGACY Streamlit UI (`farm ui`); ui/helpers.py = data helpers shared by both UIs
web/                   React + TypeScript sources of the web app (Vite, Tailwind, Recharts);
                       `make web-build` -> farm/web/static/
tests/                 pytest + hand-written HTML/CSV/JSON fixtures
docs/accuracy.md       what "accurate" means, how to read the backtest, limits and levers
docs/architecture.md   the whole system, layer by layer, written from the code
data/manual/           committed annual price series for crops with no mandi data (Rs/kg) and
                       price-floor series (paddy_msp.csv, Rs/quintal)
data/                  (gitignored) raw/, parquet/, parquet_long/, karur.duckdb
reports/               latest.md, PNGs, CSVs, plan, refresh_status.json (committed as sample output)
```

**Normalised schema** (Parquet and DuckDB): `date, state, district, market, commodity,
variety, grade, min_price, max_price, modal_price` (Rs/quintal), `arrivals_tonnes` (nullable),
`source`. `commodity` holds the canonical key from `agmarknet_ids.yaml` (e.g. `onion`), so
every source joins the same way. `market` holds the canonical name from `markets.yaml`.

## Data sources and the network caveat

* **CEDA (Ashoka University) Agmarknet mirror** - `agmarknet.ceda.ashoka.edu.in` - is the
  **primary** source. Its JSON API (`POST /api/prices`, `POST /api/quantities`, body
  `{state_id, commodity_id, district_id, calculation_type, start_date, end_date}`) needs no
  captcha or login and returns district-level daily prices (Rs/quintal, averaged over the
  markets in the district) and arrivals. `farm ingest` requests every (commodity id,
  district, calendar year) for the 10 TN districts and 3 onion benchmark districts in
  `config/ceda_ids.yaml`, plus state-level **monthly** history back to 2006 (5-year chunks)
  and supplementary series (e.g. commodity 456 "Kalihari" = gloriosa, at all-India
  `state_id 0`, Madhya Pradesh and Tamil Nadu). Raw JSON is cached per request under
  `data/raw/ceda/` (re-runs are idempotent; closed chunks are never refetched), requests
  go through a global token bucket (default 6 requests/second across 4 worker threads) with
  4 retries and exponential backoff, and row counts are logged per chunk. A
  chunk that returns exactly 500 rows may have hit a row cap: the ingest warns and splits
  it in half. Rows are stored as market `"<district> (all markets)"`, `variety = ""`,
  `grade = "ceda:<commodity id>"`, `source = "ceda"`.
  * **Size.** The full plan is ~17,500 requests (~1 h with the defaults, ~3.6 h serially; mostly the
    daily district series for ~45 commodities x 13 districts x 12 years x prices+arrivals).
    It is resumable (cache); `--no-arrivals` halves it and `-c onion -c tomato` limits it.
  * **13-month lag.** The newest CEDA date seen was 2025-10-30 (checked 2026-12-09).
  * **Coverage is uneven.** Daily data starts around 2016 for most series and is sparse
    for some districts (e.g. Dindigul onion had 466 daily rows for 2024-06 .. 2025-10).
    Monthly data goes back to 2006.
  * **Onion variety caveat.** CEDA has no variety split, so "Onion" mixes big (Bellary)
    and small (sambar/aggregatum) onion. Rows with an empty variety pass the
    `variety_filter`, so until you load per-market Agmarknet exports with a "Small"/
    "Sambar" variety, the small-onion model is priced off the mixed series. Treat the
    small-onion results as indicative and check them against Oddanchatram small-onion
    quotes.
* **Open-Meteo** (`archive-api.open-meteo.com`, `api.open-meteo.com`): free, no key.
  The archive API serves ERA5 reanalysis (~25 km grid, ~5 days behind real time) and is the
  weather history; the forecast API serves the 16-day forecast on the Weather page. Points
  and district centroids are in `config/weather_points.yaml`; series of districts with no
  point there (Erode, Namakkal, Perambalur, ...), the `local` basket and `state:TN` use the
  farm point. Open-Meteo asks non-commercial users to stay under 10,000 calls/day; a full
  weather ingest is ~35.
* **IMD seasonal outlooks** (`config/outlook.yaml`): the NE monsoon outlook for South
  Peninsular India (issued end-Sep/early Oct) and the April all-India SW monsoon forecast,
  2016-2026, entered by hand with source URLs. Three NE entries are not IMD's own national
  release (2016: RMC Chennai; 2019, 2020: the IMD-hosted SASCOF consensus). Update it each
  April and October.
* **Agmarknet 2.0** (`agmarknet.gov.in`) is now a React app whose every report form needs an
  image captcha; the old `SearchCmmMkt.aspx` endpoint is gone. The repo does **not** try to
  bypass the captcha. Use it by hand for the months CEDA does not have yet: solve the
  captcha, export CSV/Excel, then `farm ingest --from-csv <file> --state TN`. In
  `farm build-db`, per-market rows from these exports **replace the CEDA district average**
  for the same date, state, district and commodity. `farm ingest --source agmarknet` prints
  these instructions. The old HTML scraper is kept in `farm/ingest/agmarknet.py` as legacy
  (it refuses to run) because its grid parser is reused for the exports.
* **Deduplication.** `build-db` keeps one row per (date, state, district, market,
  commodity, variety, grade, source); `grade` is in the key because a crop can map to
  several CEDA commodity ids (bhindi = 85 + 155), each stored as its own row.

> **NETWORK CAVEAT.** This repository was built in a sandbox that **cannot reach** CEDA,
> Agmarknet or Open-Meteo. Open-Meteo parsing is tested only with the JSON fixtures in
> `tests/fixtures/openmeteo_*.json` (shape from Open-Meteo's documentation), and the
> concurrent CEDA fetch only with fake clients. The CEDA notes: The CEDA API shape was captured in a browser, but **the ingest code has not run
> against the live service**; parsing, chunking and the 500-row split are tested only with
> JSON fixtures in `tests/fixtures/ceda_*.json`. Start with `farm ingest --dry-run` and a
> one-commodity smoke test, and check `data/raw/ceda/last_ingest.json` (row counts,
> `capped_chunks`, failures).

## Things that are UNVERIFIED

1. **Commodity IDs** in `config/ceda_ids.yaml` and `config/agmarknet_ids.yaml`, all of them
   (taken from CEDA's commodity list, assumed equal to Agmarknet's). In particular: avarai
   mapped to "Beans" (94), whether `state_id 0` means all-India, the arrivals unit
   (assumed tonnes), and what CEDA's "Kalihari" series measures (seed or tuber, which mandis).
2. **Commodity labels** (e.g. `Ridgeguard(Tori)`, `Marigold(loose)`). These matter when
   `--from-csv` maps an export's commodity names to our keys.
3. **Market name spellings and aliases** in `config/markets.yaml` (Oddanchatram vs
   Ottanchathiram, Trichy vs Thiruverumbur, Coimbatore vs R.S. Puram, ...).
4. **Agmarknet 2.0 export format.** The CSV/Excel export columns are mapped through a
   generous alias list (legacy grid headers); check the first import.
5. **Small-onion variety labels** (`variety_filter: [small, sambar]`) in Agmarknet exports,
   and the onion variety caveat above. Check
   `SELECT DISTINCT variety, source FROM prices WHERE commodity='onion'` after ingest.
6. **CEDA column names**. The importer maps a generous alias list, so check the first import.
7. **Agronomic and cost numbers** in `config/crops.yaml` are PLACEHOLDERS unless the
   crop's `sources:` map names a URL for that field (`farm crops --sources`), and the plot
   layout in `config/plots.yaml` is a PLACEHOLDER. Replace them with your own records.
8. **Manual price series** in `data/manual/` come from news reports and parliamentary
   speeches; two gloriosa years (2019, 2020) are inferred from an undated Lok Sabha
   speech. All scenario prices are guesses.

## Model assumptions (summary; full list in the report)

* Harvest price for a planting date is the median modal price across local mandis over
  `[plant + duration − harvest_span − 10 d, plant + duration + 10 d]` in each past year.
  `harvest_span_days` covers multi-picking crops (chilli, brinjal, gourds, okra, marigold).
* Farm-gate price is the modal price × `farmgate_discount` (default 0.85).
* Bootstrap: each draw applies one historical year to every planting (this keeps the
  correlation between crops within a year) plus independent lognormal yield noise (CV 0.15).
* Optimiser: greedy with random restarts. The plot that becomes free first picks the feasible
  crop and planting week with the best `(mean − λ·(mean − p10)) / days occupied`. Constraints:
  soil, allowed planting months, a crop's share of land-time ≤ 40%, ≥ 14 days between
  same-crop planting dates (≤ 2 plots per date), and ≤ 3.0 acres planted or harvesting in any
  14-day window. Harvest labour for picking crops is pro-rated over the picking span. Among
  restarts, the plan with the highest expected margin whose p10 ≥ `--min-p10` (default 0) wins.
* Crops without a mandi series use `manual_annual` (sparse annual farm-gate prices +
  jitter) or `scenario` price models; multi-year crops are excluded unless
  `--include-multi-year` (see "Crop catalog").
* Forecasts: blended in only where backtested (see [docs/accuracy.md](docs/accuracy.md));
  with the CEDA lag that is currently nowhere, so the historical distribution (no trend)
  still drives the plan.
* Weather features (rain/temperature/ET0 anomalies, last NE and SW monsoon, IMD outlook) are
  inputs to the learned forecast models only; they reach the plan only through the
  backtested forecast (and so, with today's CEDA lag, not at all). The simulator does not
  model yield response to rain.
* Not modelled yet: water budget per well or pump, pests and disease, own-supply price
  impact, discounting of multi-year cash flows (margins are
  undiscounted sums; the report also shows an annual-equivalent margin).

## Roadmap

1. **Leading-indicator overlay** on the historical distribution: Lasalgaon/Pimpalgaon onion
   arrivals and price momentum, sowing-area reports (state agriculture department and
   MoA&FW weekly kharif/rabi sowing), ~~IMD district rainfall anomalies~~ (done as ERA5
   anomalies + IMD outlooks; IMD gridded rainfall is still unused), reservoir levels
   (CWC bulletins, Mettur/Amaravathi), and DGFT export-policy flags (onion export bans and
   minimum export prices). Use these to re-weight historical years (analogue years) rather
   than to produce a point forecast.
2. Water-budget constraint per well (pump HP × hours × well recharge by season), and a
   flood vs drip comparison.
3. Replace placeholders with TNAU norms and the farm's own season records. Add a
   per-season actuals log to calibrate yields and farm-gate discount.
4. ~~A small dashboard on top of DuckDB~~ (done: `farm ui`). Next: a water-budget view per
   well and an actuals-entry page.
5. Discounted (NPV) view of multi-year crops. Price-impact haircut for thin local markets.
