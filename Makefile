.PHONY: help data data-side data-external index figures test lint all refresh-data

help:            ## Show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

data:            ## Fetch + snapshot GFDD bulk and OGHIST classification (idempotent: verifies hashes, skips)
	uv run python -m bdi.fetch

data-side:       ## WDI/WGI side pull (Phase-2 controls; not on the index critical path)
	uv run python -m bdi.fetch --side

data-external:   ## IMF FDI + Laeven-Valencia validation data
	uv run python -m bdi.fetch --external

refresh-data:    ## Deliberate re-pull creating new date-stamped snapshots alongside old ones
	uv run python -m bdi.fetch --refresh

index:           ## Build the composite index + four sub-indices from committed snapshots
	uv run python -m bdi.clean
	uv run python -m bdi.index

figures:         ## Regenerate clusters + every paper figure from data/processed/
	uv run python -m bdi.cluster
	uv run python -m bdi.plots

test:            ## Run the pipeline-invariant test suite (offline)
	uv run pytest -q

lint:            ## Ruff check on src and tests
	uv run ruff check src tests

all: data index figures test
