# MedFlow AI Makefile
# NOTE: This Makefile is a thin wrapper delegating all work to scripts/tasks.py.
# On Windows hosts without GNU make installed, this wrapper was NOT executed locally:
#   Windows:       py -3 scripts/tasks.py <target>   (or: python scripts/tasks.py <target>)
#   macOS / Linux: python3 scripts/tasks.py <target>
# Override PYTHON on Windows if using GNU make (e.g. `make PYTHON=python setup`).

PYTHON ?= python3

.PHONY: setup seed build-frontend run test e2e lint security benchmark package clean

setup:
	$(PYTHON) scripts/tasks.py setup

seed:
	$(PYTHON) scripts/tasks.py seed

build-frontend:
	$(PYTHON) scripts/tasks.py build-frontend

run:
	$(PYTHON) scripts/tasks.py run

test:
	$(PYTHON) scripts/tasks.py test

e2e:
	$(PYTHON) scripts/tasks.py e2e

lint:
	$(PYTHON) scripts/tasks.py lint

security:
	$(PYTHON) scripts/tasks.py security

benchmark:
	$(PYTHON) scripts/tasks.py benchmark

package:
	$(PYTHON) scripts/tasks.py package

clean:
	$(PYTHON) scripts/tasks.py clean
