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
| `gbm_quantile` | Gradient-boosted trees (scikit-learn) trained on all crops and markets together. The inputs are recent prices, rolling averages and volatility, the seasonal pattern, arrivals, the state-level price and, for onion, Nashik. It predicts the q10, q50 and q90 directly. |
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
