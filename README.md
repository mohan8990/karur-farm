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

## Quickstart

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/).

```bash
make setup          # uv sync: creates .venv, installs deps + pytest
make test           # unit tests (offline, fixture-based)

# --- on a machine that can reach agmarknet.gov.in (your Mac) ---
uv run farm ingest --list-ids          # 1. verify/refresh Agmarknet IDs (see UNVERIFIED below)
uv run farm ingest --dry-run           # 2. print request count + sample URLs; open one in a browser
uv run farm ingest -c onion --start 2024-01-01   # 3. small smoke test first
make ingest                            # 4. full scrape from 2015 (slow: polite 1.5 s/request)

make analyze        # build-db -> seasonality -> harvest-dist --all -> simulate -> report
open reports/latest.md
```

### Offline / development (synthetic data)

```bash
make synth          # farm dev-synth: 10 years of SYNTHETIC daily prices
make analyze
```

Synthetic data is written to `data/parquet/synthetic/` with `source = "synthetic"`. Every CLI
command prints a red SYNTHETIC DATA banner, and the report and charts are labelled. By
default, `farm build-db` **only includes synthetic data when no real data exists**
(`--include-synthetic auto|yes|no`). Once you ingest real data, synthetic rows drop out
automatically. Delete `data/parquet/synthetic/` to be sure.

### CLI

| command | what it does |
|---|---|
| `farm ingest` | Scrape Agmarknet prices into `data/raw/agmarknet/` (raw HTML cache), then write `data/parquet/agmarknet/<commodity>.parquet`. Options: `--start/--end`, `-c onion`, `--window-days 90`, `--sleep 1.5`, `--arrivals` (best-effort), `--parse-only` (re-parse the cache with no network), `--dry-run`. |
| `farm ingest --list-ids` | Fetch the live `ddlCommodity`/`ddlState` (and, best-effort, `ddlDistrict`/`ddlMarket`) options. Writes `config/agmarknet_ids.live.yaml` and prints a diff against `config/agmarknet_ids.yaml`. |
| `farm ingest --from-csv f.csv [--state TN] [--format auto\|agmarknet\|ceda]` | Import a file you already downloaded. Accepts the Agmarknet export (including the `.xls` that is really an HTML table) or a CEDA-Ashoka extract. Writes to `data/parquet/csv_import/`. |
| `farm dev-synth` | Write SYNTHETIC data. |
| `farm build-db` | Build `data/karur.duckdb` (table `prices`, deduplicated across sources). |
| `farm seasonality` | Monthly seasonal index and YoY volatility. Writes `reports/seasonality*.csv` and `seasonality.png`. |
| `farm harvest-dist --crop small_onion --month 10` / `--all` | Harvest-window price distribution and % of years below breakeven. |
| `farm simulate [--start 2027-06-01 --labour-cap 3 --max-share 0.4 --min-gap-days 14 --risk-aversion 0.5]` | Optimise the calendar. Writes `reports/plan.csv`, `plan_summary.json` and `calendar.png`. `--calendar my.csv` (columns `plot,crop,plant`) evaluates your own plan instead (see `config/example_calendar.csv`). |
| `farm report` | Write `reports/latest.md`. |

## Layout

```
config/
  agmarknet_ids.yaml   commodity/state IDs (UNVERIFIED)
  markets.yaml         target mandis + name aliases + benchmark onion markets
  crops.yaml           agronomy & cost PLACEHOLDERS
  plots.yaml           30 plots (22 red / 8 clay PLACEHOLDER layout)
farm/
  cli.py               typer entrypoint `farm`
  config.py schema.py db.py
  ingest/agmarknet.py  scraper: URL builder, windows, cache, retries, header-driven parser, --list-ids
  ingest/csv_import.py Agmarknet export / CEDA importer
  ingest/synth.py      synthetic generator (dev only)
  analysis/seasonality.py harvest_dist.py simulate.py report.py
tests/                 pytest + hand-written HTML/CSV fixtures
data/                  (gitignored) raw/, parquet/, karur.duckdb
reports/               (gitignored) latest.md, PNGs, CSVs
```

**Normalised schema** (Parquet and DuckDB): `date, state, district, market, commodity,
variety, grade, min_price, max_price, modal_price` (Rs/quintal), `arrivals_tonnes` (nullable),
`source`. `commodity` holds the canonical key from `agmarknet_ids.yaml` (e.g. `onion`), so
every source joins the same way. `market` holds the canonical name from `markets.yaml`.

## Data sources and the network caveat

* **Agmarknet** (agmarknet.gov.in): primary source for daily prices by market. The scraper
  calls the legacy `SearchCmmMkt.aspx?Tx_Commodity=..&Tx_State=..&DateFrom=..` endpoint and parses
  the `cphBody_GridPriceData` table. Unknown district/market IDs (the default) trigger a
  **state-wide** request (`Tx_District=0&Tx_Market=0`), and rows are then filtered by market
  name. Requests are split into 90-day windows and spaced 1.5 s apart, with 4 retries and
  exponential backoff. Raw HTML is cached per (commodity, state/market, window), so reruns are
  idempotent. Closed windows are never refetched. Windows within the last 7 days are
  refetched once a day. Pages that are neither a data grid nor "No Data Found" (captcha, error
  page, layout change) are **not cached**. They are saved to `data/raw/agmarknet/_debug/` for
  inspection.
* **Arrivals** are a secondary, best-effort fetch (`--arrivals`, `Tx_Trend=1`). They are merged
  into the price rows on (date, state, market, variety).
* **CEDA-Ashoka** (ceda.ashoka.edu.in): cleaned Agmarknet extracts, imported with `--from-csv`.
* **Fallback**: if the scraper breaks, download CSV/Excel from the portal by hand and use
  `--from-csv`.

> **NETWORK CAVEAT.** This repository was built in a sandbox that **cannot reach**
> agmarknet.gov.in, data.gov.in or ceda.ashoka.edu.in. **None of the network code has
> run against the live site.** The parsers are tested only against hand-written fixtures in
> `tests/fixtures/` that mimic the known legacy page structure. Expect to adjust selectors
> or parameters on the first real run. Agmarknet has also been redesigned over time. If the
> legacy `SearchCmmMkt.aspx` endpoint is gone or needs ViewState POSTs, use the `--from-csv`
> path. Check `data/raw/agmarknet/last_ingest.json` after each run: `unmatched_markets_sample`
> lists market names the aliases failed to match.

## Things that are UNVERIFIED

1. **Agmarknet commodity IDs** in `config/agmarknet_ids.yaml`, all of them. The Carrot ID is
   unknown (`null`, skipped). So is the state code `KK` for Karnataka. Run `farm ingest --list-ids`.
2. **Commodity labels** (e.g. `Ridgeguard(Tori)`, `Snakeguard`, `Marigold(loose)`). These
   matter for `Tx_CommodityHead` and the `--list-ids` diff.
3. **Market name spellings and aliases** in `config/markets.yaml` (Oddanchatram vs
   Ottanchathiram, Trichy vs Thiruverumbur, Coimbatore vs R.S. Puram, ...).
4. **HTML selectors and parameters**: table id `cphBody_GridPriceData`, header text, the
   `Tx_Trend` codes (0 = price, 1 = arrivals, 2 = both), the date format `DD-Mon-YYYY`, and the
   postback emulation used for district/market dropdowns.
5. **Small-onion variety labels** (`variety_filter: [small, sambar]`). Check
   `SELECT DISTINCT variety FROM prices WHERE commodity='onion'` after ingest.
6. **CEDA column names**. The importer maps a generous alias list, so check the first import.
7. **Every agronomic and cost number** in `config/crops.yaml` and the plot layout in
   `config/plots.yaml` is a PLACEHOLDER. Replace them with TNAU cost-of-cultivation norms
   (agritech.tnau.ac.in) and your own records.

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
* Not modelled yet: water budget per well or pump, pests and disease, own-supply price
  impact, price trends and forecasts. Jasmine is included but **disabled**: it is perennial
  and needs its own multi-year model.

## Roadmap

1. **Leading-indicator overlay** on the historical distribution: Lasalgaon/Pimpalgaon onion
   arrivals and price momentum, sowing-area reports (state agriculture department and
   MoA&FW weekly kharif/rabi sowing), IMD district rainfall anomalies, reservoir levels
   (CWC bulletins, Mettur/Amaravathi), and DGFT export-policy flags (onion export bans and
   minimum export prices). Use these to re-weight historical years (analogue years) rather
   than to produce a point forecast.
2. Water-budget constraint per well (pump HP × hours × well recharge by season), and a
   flood vs drip comparison.
3. Replace placeholders with TNAU norms and the farm's own season records. Add a
   per-season actuals log to calibrate yields and farm-gate discount.
4. A small dashboard (e.g. Streamlit) on top of DuckDB.
5. Jasmine/perennial NPV module. Price-impact haircut for thin local markets.
