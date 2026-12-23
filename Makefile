PYTHON ?= python

.PHONY: data check test results demo
data:   ## download the official CMS files and build the tables (about 1 GB of traffic)
	$(PYTHON) -m sameowner.fetch
	$(PYTHON) -m sameowner.build
check:  ## prove that no row knows the future
	$(PYTHON) -m sameowner.leakcheck
results:  ## recompute every number from the saved predictions, without a token
	$(PYTHON) -m sameowner.report
demo:   ## rebuild the pictures and the demo page from the tables and the saved predictions, then record the animation and the video
	$(PYTHON) -m sameowner.pictures
	$(PYTHON) -m sameowner.demo
	$(PYTHON) -m sameowner.record
test:
	ruff check src tests
	pytest -q
