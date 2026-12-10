# What "accurate" means here

You asked for forecasting and for the model to be accurate. Nobody can promise that a
mandi price forecast will be accurate. Onion and tomato prices can double or halve in a
few weeks because of rain somewhere else, an export ban or a glut. What this repo can do:

1. **Measure** how wrong each forecasting method would have been in the past, as if it had
   been run month by month with only the data available at that time.
2. **Use a model only where it clearly beat simple rules** in that test, and fall back to
   the simple rules everywhere else.
3. **Be honest about the range.** Give a price *band* (q10 to q90), check that the band
   held about 8 times out of 10, and label anything outside the tested range.

So "accurate" means **better than the obvious alternatives, by a measured margin, on past
data**. It never means "right".

## The models

All of them forecast the monthly modal price (Rs/quintal) 1 to 9 months ahead. Nine months
is the longest crop cycle the planner uses.

| model | idea |
|---|---|
| `climatology` | No forecast. Uses the spread of prices seen in that calendar month in past years. It is what the planner did before forecasting existed (`harvest-dist`). |
| `seasonal_naive` | Last year's price for the same month, scaled by how much prices moved over the last 12 months. A tough baseline for seasonal crops. |
| `gbm_quantile` | Gradient-boosted trees (scikit-learn) trained on all crops and markets together. The inputs are recent prices, rolling averages and volatility, the seasonal pattern, arrivals, the state-level price, for onion Nashik, and (by default) the weather block described below. It predicts the q10, q50 and q90 directly. |
| `ridge` | A simple linear model on the same inputs. It is a cheap check: if trees beat it only slightly, the extra complexity is not worth it. |

Every feature is defined in one place: `farm/forecast/features.py`.

## How the backtest works

`farm backtest` (also a step of `farm refresh`) runs a **rolling-origin backtest**:

```
train on 2016-2020  -> forecast every month of 2021, 1..9 months ahead
train on 2016-2021  -> forecast every month of 2022, 1..9 months ahead
...
train on 2016-2024  -> forecast every month of 2025
```

Each fold only uses targets that were already known at its cutoff (31 Dec of the training
year), so no fold sees the future. The seasonal pattern used as an input is also
recomputed inside each fold. All four models are scored on the **same** rows. The results
go to `reports/forecast_backtest.md` (readable), `reports/forecast_backtest.parquet` (every
number) and `reports/forecast_selection.json` (the chosen model and the evidence).

## How to read the numbers

Each cell in `forecast_backtest.md` reads `MAPE% / coverage / skill`.

* **MAPE** is the average error of the median forecast as a share of the actual price.
  20% means the middle forecast was typically off by a fifth. For volatile vegetables,
  30-40% at 6 months is normal. Do not expect single digits.
* **Coverage** is how often the actual price landed inside the q10 to q90 band. It should
  be about **0.80**. If it is much lower (say 0.5), the band is too narrow: the model is
  overconfident and the real risk is bigger than it shows. If it is much higher (0.95+), the
  band is wider than it needs to be.
* **Skill** compares the model with `seasonal_naive` using the **pinball loss**, a score
  for quantile forecasts that rewards a band that is both narrow and right. `skill = 1 -
  model loss / seasonal-naive loss`:
  * `+0.20` means the model's losses were 20% smaller than seasonal-naive's. That is a
    real improvement.
  * `0.00` means no better. `seasonal_naive` always has skill 0 by definition.
  * A negative value means worse than the simple rule.

**Model selection is automatic and conservative.** For each crop and horizon the model
with the lowest pinball loss wins, with two conditions. `gbm_quantile` or `ridge` is
only preferred over `seasonal_naive` if it is at least **5% better**
(`farm backtest --margin`) **and** the backtest had at least **24 forecast months**
(`--min-origins`). A crop with less than 3 years of history always gets `climatology`. Each
crop's section ends with a plain-English verdict, for example: *"GBM beats seasonal-naive by
the margin at 1-4 months, not beyond; use climatology at 5-9 months."*

## Weather features and the IMD outlook

Since this version the learned models (GBM and ridge) can also see the weather. The
inputs, all defined in `farm/forecast/features.py`:

| feature | meaning |
|---|---|
| `rain_anom_1` | rain in the origin month vs its 1991-2020 normal, `log((rain+1)/(normal+1))` (0 = normal, -0.69 = half) |
| `rain_anom_3` | the same over the last 3 months pooled |
| `ne_anom_last` | the last **completed** NE monsoon (Oct-Dec): this year's from December, last year's before that |
| `swm_anom_last` | the last completed SW monsoon (Jun-Sep): this year's from September |
| `tmax_anom_1` | mean daily maximum temperature of the origin month minus normal, deg C |
| `et0_anom_3` | reference evapotranspiration over the last 3 months vs normal (log ratio) |
| `bench_rain_anom_3` | `rain_anom_3` at Nashik, for onion only |
| `outlook_cat` | IMD's seasonal outlook **as issued** (below -1, normal 0, above +1), see below |

The weather comes from ERA5 (Open-Meteo archive) at the series' own point: the district
centroid for `district:` series of the five core districts, the farm point for everything
else (`local`, `state:TN`, other districts). `config/weather_points.yaml` holds the map.

**Why these features cannot see the future.** Every window ends at the origin month, and a
month is used only once every one of its days is in the data. The NE monsoon feature
switches to this year's season only at the December origin, when October-December is
complete. `outlook_cat` uses `config/outlook.yaml`, a hand-kept list of what IMD
*forecast* before each season, with its publication date. At an origin month the feature
is the latest outlook published on or before the **last day** of that month, for a season
that has not ended yet. That is exactly what you could have read in the paper then. Between
January and the April SW forecast there is no such outlook, so the feature is missing.
`tests/test_weather.py` changes all the weather after an origin and checks that no feature
at the origin moves. Two small caveats. First, the normals use 1991-2020, so for backtest
origins in 2016-2020 the normal includes a few later years (normals move very slowly).
Second, ERA5 is a reanalysis published about 5 days after the fact; it is not the station
reading a farmer saw on the day.

**How to read the comparison.** In every fold the learned models are fitted twice on the
same rows: with and without the weather block. `forecast_backtest.md` ends with a
"Weather features: with vs without" section:

* `change` = pinball(with weather) / pinball(without) - 1. **Negative = the weather
  helped.** -5% means 5% less loss.
* The first table pools every scored forecast. The last table keeps only the forecasts made
  after a weak NE monsoon (last Oct-Dec rain < 75% of normal) for a target month in
  January-May. That is where a monsoon effect on prices would show, if there is one.
* The **verdict** line says whether the GBM improved by at least 2% anywhere, and how many
  weak NE seasons the data holds.
* Model selection uses whichever set `config/forecast.yaml` (`forecast.use_weather`, default
  `true`) or `farm backtest --no-weather` picked. The comparison is reported either way.

**What the synthetic run shows (INVENTED data).** `farm dev-synth` now also writes
synthetic weather with an occasional failed NE monsoon, and **adds an invented price
response**: vegetable prices rise in February-April after a weak NE monsoon, by
`0.6 x (1 - rain/normal)` in log terms (about +40% after a failed season). This link is
made up so the pipeline has something to find. It says nothing about real markets. On the
default 10 years of synthetic prices (2016-2025), the weather block **did not help**. The
pooled GBM pinball moved between 0% and +0.6% (slightly worse) at every horizon, and even
in the weak-NE slice vegetables got +0.1% to +5.6% worse. The record holds 4 weak NE
seasons (2015, 2017, 2021, 2025); the price response to 2025 falls after the data ends,
and the first fold's training years contain the response to only two (2015, 2017). A tree
model splits on the few values it has seen, so the 2021 season (42% of normal) still
looked "normal" next to 2017 (15%). With 20 years of synthetic prices (same
generator, `farm dev-synth --years 20`, 10 folds), the GBM did start to find the link:
-2.4% to -3.4% pinball at 4-9 months ahead for vegetables after a weak NE monsoon, and about
0% pooled over everything.

**What that means for real data.** A real monsoon-to-price link is likely weaker and
noisier than the invented one, and CEDA daily data starts around 2016. So expect the real
comparison to show little or nothing at first. That is a result, not a bug. If the real
report shows no gain, set `forecast.use_weather: false`, because the extra features add a
little noise. The state-level monthly series from 2006 gives more NE seasons; it is the
best place for a weather signal to appear. The NE outlook is IMD's for South Peninsular
India. The SW outlook on file is IMD's April **all-India** forecast, not a Tamil Nadu one.
Three NE entries come from RMC Chennai or the IMD-hosted SASCOF forum rather than IMD's
national release (marked in the file).

## How the forecast is used, and the staleness problem

`farm forecast` writes `reports/forecast_latest.md`. It gives q10/q50/q90 for every crop,
market scope and horizon, and names the model used for each. It also opens with a
**STALENESS** line.

The CEDA archive lags about **13 months**. The forecast starts from the last month with
data (the *origin*), not from today. If the origin is 2025-10 and today is 2026-12, then:

* horizons 1-9 from the origin cover Nov 2025 to Jul 2026, months that have already
  happened but are not yet in the data;
* every month after today is **more than 9 months past the origin**. That is beyond
  anything the backtest tested, so those rows are labelled **"beyond tested range —
  climatology only"**.

`harvest-dist`, `simulate` and `refresh` take `--method empirical|forecast|blend`
(default `blend`: half forecast, half history). The forecast is only blended in when the
harvest month is 1-9 months after the origin **and** a non-climatology model was chosen.
Otherwise the planner uses the historical distribution, as before. The report, the
Harvest-window page (`Distribution produced by: ...`) and `reports/refresh_status.json`
say which applied. **With today's 13-month lag, that is history only for every planting.**
This is the correct, honest outcome, not a bug.

## Known limits

* **13-month lag** (see above). This is the biggest limit by far.
* **Onion varieties are mixed.** CEDA has no variety split, so "onion" blends big Bellary
  onion and small (sambar) onion. The small-onion forecast is priced off that mixed series.
  Check it against Oddanchatram small-onion quotes.
* **District averages.** CEDA prices are averaged over a district's markets. A single
  mandi can differ.
* **Placeholder costs and yields.** Most costs and yields in `config/crops.yaml` are
  PLACEHOLDERS (`farm crops --sources` shows which ones). A perfect price forecast still
  gives a wrong margin if the cost is wrong.
* **Short history.** About 10 years of daily data means only about 5 backtest folds. A
  5% edge measured on 60 months can be partly luck. The state-level monthly series goes
  back to 2006 and gives more folds.
* **Synthetic data.** Until you run `farm refresh` with real data, every backtest number
  in this repo comes from `farm dev-synth` prices, which have a cleaner structure than real
  markets. Synthetic results say nothing about real accuracy.
* **Price floors.** Paddy (MSP + Tamil Nadu incentive, `data/manual/paddy_msp.csv`) and
  sugarcane (FRP) have floors. Future seasons reuse the latest known value, which is
  conservative while MSP and FRP keep rising. The floor applies to the modal price before
  the farm-gate discount, so DPC sales (no commission) are slightly understated.

## Your levers to improve accuracy

1. **Fresh Agmarknet data.** Download the last 12-13 months from Agmarknet 2.0 (captcha,
   by hand) for your main crops and import them with
   `farm ingest --from-csv <file> --state TN`. This moves the forecast origin close to today
   and puts real plantings inside the tested 1-9 month range. Nothing else helps as much.
2. **Run the full ingest once** (`farm refresh --profile full`). It adds arrivals (a
   useful input) and more districts.
3. **Real costs and yields.** Replace the placeholders in `config/crops.yaml` with your
   own records, and keep a per-season log of what you actually got.
4. **Sambar onion quotes.** Small-onion prices from Oddanchatram (or per-market Agmarknet
   exports with the variety column) fix the mixed-onion problem.
5. **Re-run `farm refresh` monthly.** The backtest and the model choice update
   automatically. If a model stops beating the baseline, it stops being used.
6. **Check the weather comparison on real data** (end of `forecast_backtest.md`). Keep
   `forecast.use_weather: true` only if it shows a gain; add each new IMD outlook to
   `config/outlook.yaml` in April and October.
