PYTHON ?= python3
VENV := .venv
PY := $(VENV)/bin/python

.PHONY: setup data test clean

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

# Remove generated build output and the published site.
clean:
	rm -rf build site
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
