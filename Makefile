# One-command entry points. Run `make` (or `make all`) from this folder.
PYTHON ?= python3

.PHONY: all install run test notebook apply download clean

all: install test run         ## install deps, run tests, run full backtest

install:                      ## install Python dependencies
	$(PYTHON) -m pip install -r requirements.txt

test:                         ## 7 sanity tests (costs, timing, no-lookahead, Kalman, VR, OU MLE, Leung-Li)
	$(PYTHON) tests/test_core.py

run:                          ## full pipeline on data/ -> results/<SYMBOL>/ (metrics, trades, figures)
	$(PYTHON) run.py --data-dir data --out results

notebook:                     ## execute strategy_walkthrough.ipynb top to bottom (outputs saved in place)
	$(PYTHON) -m jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=900 strategy_walkthrough.ipynb

apply:                        ## frozen params on new data: make apply SYMBOL=BTCUSDT DATA=hidden.csv
	$(PYTHON) run.py --apply-params results/$(SYMBOL)/params.json --data $(DATA) --symbol $(SYMBOL) --out results/unseen

download:                     ## re-download 2021-2025 daily data from Binance, then run
	$(PYTHON) run.py --download --data-dir data --out results

clean:                        ## remove generated outputs
	rm -rf results src/__pycache__ tests/__pycache__
