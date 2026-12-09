# Karur farm: crop selection & mandi price analysis
# All targets use uv (https://docs.astral.sh/uv/).
START ?= 2015-01-01
FARM  = uv run farm

.PHONY: setup ingest build-db analyze synth test clean-reports

setup:            ## create .venv and install deps (incl. pytest)
	uv sync

ingest:           ## pull CEDA mirror prices (run on a machine that can reach agmarknet.ceda.ashoka.edu.in)
	$(FARM) ingest --start $(START)

build-db:         ## build data/karur.duckdb from data/parquet
	$(FARM) build-db

analyze: build-db ## seasonality + harvest distributions + simulate + markdown report
	$(FARM) seasonality
	$(FARM) harvest-dist --all
	$(FARM) simulate
	$(FARM) report

synth:            ## generate SYNTHETIC dev data (no network needed)
	$(FARM) dev-synth

test:
	uv run pytest

clean-reports:
	rm -f reports/*.md reports/*.png reports/*.csv reports/*.json
