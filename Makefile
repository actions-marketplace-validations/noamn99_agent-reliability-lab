PY ?= .venv/bin/python
JOBS ?= 8

.PHONY: reproduce install install-matrix run matrix report test clean

reproduce:            ## install everything, run the full matrix, render the report, run tests
	./scripts/reproduce.sh

install:              ## install the default client versions
	$(PY) -m arl install

install-matrix:       ## install every client version in clients.toml
	$(PY) -m arl install --matrix

run:                  ## run all scenarios against the default client versions
	$(PY) -m arl run --jobs $(JOBS)

matrix:               ## run all scenarios against every client version
	$(PY) -m arl run --matrix --jobs $(JOBS)

report:               ## render report/index.html from results/latest.json
	$(PY) -m arl report

test:                 ## run the unit and integration tests
	$(PY) -m pytest -q

clean:
	rm -rf .clients .pytest_cache
