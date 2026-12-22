PYTHON ?= python

.PHONY: data check test
data:   ## download the official CMS files and build the tables (about 1 GB of traffic)
	$(PYTHON) -m sameowner.fetch
	$(PYTHON) -m sameowner.build
check:  ## prove that no row knows the future
	$(PYTHON) -m sameowner.leakcheck
test:
	ruff check src tests
	pytest -q
