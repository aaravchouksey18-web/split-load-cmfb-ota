PY ?= python3
.PHONY: all sims figures checks
all: sims figures
sims:            ## every simulation, about 2-3 minutes on 12 cores
	$(PY) scripts/run_all.py
figures:
	$(PY) scripts/make_figures.py
	$(PY) scripts/make_numbers.py
checks:          ## do the conclusions depend on testbench choices?
	$(PY) scripts/check_methods.py
