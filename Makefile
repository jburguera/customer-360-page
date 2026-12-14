PYTHON ?= python3
VENV := .venv
PY := $(VENV)/bin/python
CLI := $(PY) -m customer360

.PHONY: setup data test demo results all screenshot clean

# Create the virtual environment and install pinned dependencies.
setup:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -r requirements.txt

# Write the three synthetic nights, their truth files and data/MANIFEST.sha256.
data:
	$(PY) -m generator

# Run the test suite.
test:
	$(PY) -m pytest -q

# The three nights in a row over an empty site/. Night 2 must be blocked (exit code 1).
demo:
	rm -rf build site
	$(CLI) nightly --snapshot 2026-06-01 --now 2026-06-01T04:00:00Z
	$(CLI) nightly --snapshot 2026-06-02 --now 2026-06-02T04:00:00Z; test $$? -eq 1
	$(CLI) nightly --snapshot 2026-06-03 --now 2026-06-03T04:00:00Z

# Write docs/results.md from the demo's reports and logs; fails if a figure is off.
results:
	$(PY) scripts/write_results.py

# Data, tests, demo and results, in that order.
all: data test demo results

# Picture of the published page in docs/screenshot.png (needs a local Chromium-based browser).
screenshot:
	$(PY) scripts/screenshot.py

# Remove generated build output and the published site.
clean:
	rm -rf build site
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
