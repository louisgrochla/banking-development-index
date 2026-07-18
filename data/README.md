# Data

## Provenance

| Snapshot | Source | Vintage | License |
|---|---|---|---|
| `raw/gfdd_2022-09.parquet` (+ `gfdd_metadata_2022-09.parquet`) | World Bank Global Financial Development Database, bulk Excel | September 2022 release; annual data through 2021; 214 economies, 108 indicators | CC-BY-4.0 |
| `raw/oghist.parquet` | World Bank historical country income classifications (OGHIST workbook, "Country and Lending Groups") | Fiscal-year columns; the pipeline selects the calendar-2004 column per `config.yaml` | CC-BY-4.0 |

`raw/manifest.json` records for every snapshot: source URL, download date, sha256 of the
original file, row/column counts. Analysis code reads only these snapshots — never a live
API — so results cannot shift when the World Bank revises data. A refresh is a deliberate
`make refresh-data`, which writes new date-stamped snapshots alongside the old ones.

## Attribution

Contains data from: **The World Bank: Global Financial Development Database** and
**The World Bank: Country and Lending Groups (historical classification)**, licensed under
CC-BY-4.0. The data has been reshaped (Excel → parquet, long format) but values are
unmodified.

## Directories

- `raw/` — committed, immutable, date-stamped snapshots + manifest (the reproducibility anchor)
- `interim/` — regenerable intermediates from `bdi.clean` (gitignored)
- `processed/` — final analysis panel, sub-indices, composite index (regenerable via `make index`, committed anyway so reviewers can inspect without running anything)
