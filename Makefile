PYTHON ?= python3
VENV := .venv
PY := $(VENV)/bin/python

.PHONY: setup clean

# Create the virtual environment and install pinned dependencies.
setup:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -r requirements.txt

# Remove generated build output and the published site.
clean:
	rm -rf build site
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
