# Karur farm: crop selection & mandi price analysis
# All targets use uv (https://docs.astral.sh/uv/).
START ?= 2015-01-01
FARM  = uv run farm

.PHONY: setup setup-ui setup-web serve web-dev web-build ingest weather build-db analyze refresh refresh-quick status ui synth test clean-reports

setup:            ## create .venv and install deps (incl. pytest)
	uv sync

setup-ui:         ## also install the LEGACY Streamlit UI deps (streamlit, plotly)
	uv sync --extra ui

setup-web:        ## install the web app deps (fastapi, uvicorn); the built UI is committed, no Node needed
	uv sync --extra web

serve:            ## the web app at http://localhost:8787 (opens a browser)
	uv run --extra web farm serve

web-dev:          ## develop the UI: API on :8787 + Vite hot reload on :5173 (needs Node 18+)
	cd web && npm install
	trap 'kill 0' INT TERM EXIT; \
	KARUR_FARM_ROOT=$(CURDIR) uv run --extra web uvicorn --factory farm.web.app:create_app --port 8787 --reload --reload-dir farm & \
	cd web && npm run dev

web-build:        ## rebuild the UI bundle into farm/web/static/ (commit the result)
	cd web && npm ci && npm run build
	rm -rf farm/web/static && cp -r web/dist farm/web/static

ingest:           ## pull CEDA mirror prices (run on a machine that can reach agmarknet.ceda.ashoka.edu.in)
	$(FARM) ingest --start $(START)

weather:          ## weather history only (Open-Meteo archive, ~35 requests; run on a machine with network)
	$(FARM) ingest --source weather

build-db:         ## build data/karur.duckdb from data/parquet
	$(FARM) build-db

analyze: build-db ## seasonality + harvest distributions + simulate + markdown report
	$(FARM) seasonality
	$(FARM) harvest-dist --all
	$(FARM) simulate
	$(FARM) report

refresh:          ## everything: FULL CEDA ingest (asks first; ~17.5k requests) -> build-db -> ... -> report
	$(FARM) refresh --profile full

refresh-quick:    ## everything with the QUICK ingest (5 core districts, tier A/B, prices only)
	$(FARM) refresh --profile quick

status:           ## show reports/refresh_status.json
	$(FARM) status

ui:               ## LEGACY Streamlit UI at http://localhost:8501 (`make serve` is the primary app)
	uv run --extra ui farm ui

synth:            ## generate SYNTHETIC dev data (no network needed)
	$(FARM) dev-synth

test:
	uv run pytest

clean-reports:
	rm -f reports/*.md reports/*.png reports/*.csv reports/*.json
