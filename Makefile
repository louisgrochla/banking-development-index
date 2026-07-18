.PHONY: data data-side index figures test lint all refresh-data

data:            ## Fetch + snapshot GFDD bulk and OGHIST classification (idempotent: verifies hashes, skips)
	uv run python -m bdi.fetch

data-side:       ## Non-blocking WDI/WGI side pull (Phase-2 series)
	uv run python -m bdi.fetch --side

refresh-data:    ## Deliberate re-pull creating new date-stamped snapshots alongside old ones
	uv run python -m bdi.fetch --refresh

index:           ## Build the composite index + four sub-indices from committed snapshots
	uv run python -m bdi.clean
	uv run python -m bdi.index

figures:         ## Regenerate clusters + every paper figure from data/processed/
	uv run python -m bdi.cluster
	uv run python -m bdi.plots

test:
	uv run pytest -q

lint:
	uv run ruff check src tests

all: data index figures test
