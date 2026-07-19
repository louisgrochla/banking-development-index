# Data

## Provenance

| Snapshot | Source | Vintage / coverage | License / terms |
|---|---|---|---|
| `raw/gfdd_2022-09.parquet` (+ `gfdd_metadata_2022-09.parquet`) | World Bank Global Financial Development Database, bulk Excel (committed in `raw/original/`) | September 2022 release; annual data through 2021; 214 economies, 108 indicators | CC-BY-4.0 |
| `raw/oghist.parquet` | World Bank historical country income classifications (OGHIST workbook, "Country and Lending Groups"; committed in `raw/original/`) | Fiscal-year columns; the pipeline selects the calendar-2004 column per `config.yaml` | CC-BY-4.0 |
| `raw/wdi_wgi.parquet` | World Bank API v2 via `wbgapi` — 13 WDI series (growth, controls, splice mirrors) + 6 Worldwide Governance Indicators estimates | Annual, 2000–2025 pull window | CC-BY-4.0 |
| `raw/imf_fdi.parquet` | IMF Financial Development Index (Svirydzenka 2016), `IMF.MCM:FDI` dataset via the DBnomics mirror | Annual, 1980–2021, 182 economies; **used for comparison/validation only**, never as an index input | IMF data; reuse with attribution — cite Svirydzenka (2016) and the IMF FDI dataset |
| `raw/lv_banking_crises.parquet` | Systemic banking crisis start years extracted from Laeven & Valencia (2020), "Systemic Banking Crises Database II", *IMF Economic Review* 68, Springer supplementary material | 151 episodes, 1970–2017; **used for validation only** | Derived factual extraction (country, crisis start year) with citation; the original supplementary workbook is *not* redistributed here — `fetch.py --external` downloads it from the publisher on demand (URL + sha256 in the manifest) |

`raw/manifest.json` records for every snapshot: source URL, download date, sha256 of the
original file where applicable, and row counts. Analysis code reads only these
snapshots — never a live API — so results cannot shift when upstream data is revised.
A refresh is a deliberate `make refresh-data`, which writes new date-stamped snapshots
alongside the old ones.

## Attribution

Contains data from: **The World Bank: Global Financial Development Database**,
**The World Bank: Country and Lending Groups (historical classification)**,
**The World Bank: World Development Indicators** and **Worldwide Governance
Indicators**, all licensed under CC-BY-4.0 (values unmodified; reshaped
Excel/API → parquet). Comparison and validation data: **IMF Financial Development
Index** (Svirydzenka, K. (2016), "Introducing a New Broad-based Index of Financial
Development", IMF WP/16/5) accessed via DBnomics; crisis dates from **Laeven, L. &
Valencia, F. (2020)**, "Systemic Banking Crises Database II", *IMF Economic Review*
68(2), 307–361.

## Directories

- `raw/` — committed, immutable, date-stamped snapshots + manifest (the reproducibility anchor)
- `interim/` — regenerable intermediates from `bdi.clean` (gitignored)
- `processed/` — final analysis panel, sub-indices, composite index, clusters (regenerable via `make index` / `make figures`, committed anyway so reviewers can inspect without running anything)
