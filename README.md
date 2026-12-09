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
| `farm crops [--tier A] [--category flower] [--multi-year/--sub-annual] [--sources] [--markdown]` | Print the crop catalog. |
| `farm simulate --include-multi-year [--max-multi-year-share 0.2]` | Let the optimiser plant multi-year crops (excluded by default). |
| `farm report` | Write `reports/latest.md`. |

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
  agmarknet_ids.yaml   commodity/state IDs (UNVERIFIED)
  markets.yaml         target mandis + name aliases + benchmark onion markets
  crops.yaml           62-crop catalog: agronomy, costs, tiers, price sources (mostly PLACEHOLDERS)
  plots.yaml           30 plots (22 red / 8 clay PLACEHOLDER layout)
farm/
  cli.py               typer entrypoint `farm`
  config.py schema.py db.py
  ingest/agmarknet.py  scraper: URL builder, windows, cache, retries, header-driven parser, --list-ids
  ingest/csv_import.py Agmarknet export / CEDA importer
  ingest/synth.py      synthetic generator (dev only)
  analysis/seasonality.py harvest_dist.py simulate.py report.py
tests/                 pytest + hand-written HTML/CSV fixtures
data/manual/           committed annual price series for crops with no mandi data (Rs/kg)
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
* Not modelled yet: water budget per well or pump, pests and disease, own-supply price
  impact, price trends and forecasts, discounting of multi-year cash flows (margins are
  undiscounted sums; the report also shows an annual-equivalent margin).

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
5. Discounted (NPV) view of multi-year crops. Price-impact haircut for thin local markets.
