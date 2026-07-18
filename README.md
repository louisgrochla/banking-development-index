# banking-development-index

**Status: Phase 1 in progress — first-pass index under construction.**

Banking-sector development is multidimensional — depth, access, efficiency, stability —
but the growth literature mostly measures it with a single proxy (private credit / GDP).
This project builds a data-driven multidimensional banking-development index for
developing economies from the World Bank Global Financial Development Database,
and uses it to study the banking–growth relationship.

Full write-up, headline figure, and quickstart land at the end of Phase 1.

## Quickstart

```bash
uv sync
make all    # data -> index -> figures -> test
```

## Data

World Bank Global Financial Development Database (Sept 2022 vintage, data through 2021,
CC-BY-4.0) + World Bank historical income classifications. Raw snapshots are committed
under `data/raw/` with a sha256 manifest — analysis never touches a live API.
See `data/README.md`.
