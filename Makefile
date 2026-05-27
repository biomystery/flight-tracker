PYTHON := python3
VENV   := .venv
PIP    := $(VENV)/bin/pip
PY     := $(VENV)/bin/python

.PHONY: setup venv ingest-mock ingest analyze report pipeline clean clean-all test lint help

## ── Setup ──────────────────────────────────────────────────────────────────

venv:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip

setup: venv
	$(PIP) install -r requirements.txt
	@echo "Setup complete. Activate with: source $(VENV)/bin/activate"

## ── Daily workflow ──────────────────────────────────────────────────────────

ingest-mock:
	$(PY) -m src.main ingest --source mock --days-back 0
	@echo "Today's mock prices ingested."

# Usage: make ingest SOURCE=trip_manual INPUT=data/raw/trip_2026-05-26.json
ingest:
	$(PY) -m src.main ingest --source $(SOURCE) --input $(INPUT)

analyze:
	$(PY) -m src.main analyze

report:
	$(PY) -m src.main report

# Full daily cycle (mock data source):
pipeline:
	$(PY) -m src.main pipeline --days-back 30

# Full daily cycle with a real manual input:
pipeline-manual:
	@echo "Usage: make pipeline-manual SOURCE=trip_manual INPUT=data/raw/trip_YYYY-MM-DD.json"
	$(PY) -m src.main ingest --source $(SOURCE) --input $(INPUT)
	$(PY) -m src.main analyze
	$(PY) -m src.main report

## ── Tests ───────────────────────────────────────────────────────────────────

test:
	$(PY) -m pytest tests/ -v

test-fast:
	$(PY) -m pytest tests/ -x -q

## ── Cleanup ─────────────────────────────────────────────────────────────────

clean:
	rm -f data/processed/*.csv data/processed/*.db
	rm -f output/*.csv output/*.html output/*.png output/*.md

clean-all: clean
	rm -rf $(VENV) __pycache__ src/__pycache__ adapters/__pycache__ tests/__pycache__
	find . -name "*.pyc" -delete

## ── Help ────────────────────────────────────────────────────────────────────

help:
	@echo ""
	@echo "LAX→NKG Flight Price Tracker"
	@echo "─────────────────────────────────────────────────────"
	@echo "  make setup            Install dependencies in virtualenv"
	@echo ""
	@echo "  make ingest-mock      Ingest today's mock prices"
	@echo "  make ingest SOURCE=trip_manual INPUT=data/raw/trip_XXX.json"
	@echo "                        Ingest from a manual capture file"
	@echo "  make analyze          Run analysis and generate plots"
	@echo "  make report           Generate markdown report"
	@echo "  make pipeline         Full mock pipeline (ingest 30d + analyze + report)"
	@echo ""
	@echo "  make test             Run all tests"
	@echo "  make clean            Remove generated outputs"
	@echo ""
