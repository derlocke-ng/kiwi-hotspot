.PHONY: run gui test lint fmt setup check tunnel
PY := $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)
export PYTHONPATH := src

setup:   ## a venv with the test and lint tools (GTK comes from the system)
	python3 -m venv --system-site-packages .venv
	.venv/bin/python -m pip install -q pytest ruff

run:     ## the command: make run ARGS="exits"
	$(PY) -m kiwi_hotspot $(ARGS)

gui:     ## the window, from the checkout
	$(PY) -m kiwi_hotspot.ui

test:
	$(PY) -m pytest tests/unit -q

lint:
	.venv/bin/ruff check src tests daemon/kiwi-hotspotd
	.venv/bin/ruff format --check src tests

fmt:
	.venv/bin/ruff format src tests
	.venv/bin/ruff check --fix src tests daemon/kiwi-hotspotd

tunnel:  ## a client's path through the daemon's firewall and tunnel, in two containers
	bash tests/tunnel.sh

check:   ## what CI runs
	bash tools/kit-check.sh
	bash tools/check-version.sh
	bash -n install.sh tests/*.sh tests/tunnel/*.sh tools/*.sh
	$(MAKE) test
