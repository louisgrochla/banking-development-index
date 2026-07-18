# banking-development-index

**A data-driven multidimensional index of banking-sector development for developing
economies** — depth, access, efficiency, stability — built from World Bank data with
a fully reproducible pipeline.

> Banking-sector development is multidimensional, but the growth literature mostly
> measures it with one proxy: private credit / GDP. Different proxies "appear to make
> the same point but measure different concepts." This project measures the concept
> properly — and the data agrees that it matters: **the stability dimension
> *anti-correlates* with depth-based measures** (pooled corr −0.28), so a single
> depth proxy doesn't just under-describe banking development, it actively mis-scores
> its stability.

![Country typology](figures/fig1_country_clusters.png)

**The headline result.** 106 developing economies cluster into three banking
profiles that are *not* an income gradient (adjusted Rand index vs World Bank income
groups: 0.21):

| Profile | n | depth | access | efficiency | stability |
|---|---|---|---|---|---|
| Shallow systems | 44 | 0.19 | 0.15 | 0.46 | 0.51 |
| **Broad but fragile** | 39 | 0.50 | **0.64** | 0.73 | **0.38** |
| Deep & stable, narrow access | 23 | 0.68 | 0.32 | 0.86 | 0.61 |

## What's in the index

14 GFDD indicators across the four dimensions of the Čihák et al. (2012) framework,
screened for developing-economy coverage (every exclusion is recorded with its
reason in `config.yaml`), aggregated by within-pillar PCA (squared-PC1-loading
weights, IMF FD-Index recipe) into four sub-indices and an equal-weighted composite.
**1,878 country-years, 120 countries (46 low-income), 2004–2021.**

Validation so far:

- corr(composite, raw private credit/GDP) = **0.71** — anchored in the standard
  proxy, far from redundant with it.
- corr(composite, IMF Financial Institutions sub-index) = **0.77** over 115
  overlapping countries — and the rank divergence from the IMF index correlates
  **0.57** with our stability pillar: the disagreement is precisely the dimension
  the IMF index lacks.
- Attrition audited by income group at every pipeline stage (notebook 02); the
  ≥3-of-4-pillar composite rule keeps low-income countries in the sample.

## Quickstart

```bash
uv sync
make all        # data -> index -> figures -> tests, fully offline after first pull
```

Every analysis input is a committed, sha256-manifested snapshot in `data/raw/`
(World Bank GFDD Sept-2022 vintage, CC-BY-4.0) — results cannot shift when upstream
data is revised, and CI re-derives the index and figures from the pinned snapshots
on every push.

## Repo tour

| Path | What |
|---|---|
| `config.yaml` | Single source of truth: sample rule, window, frozen indicator set (+ auditable exclusions), screens, seed |
| `src/bdi/fetch.py` | Snapshot layer: GFDD bulk + OGHIST historical income classification (`--side`: WDI/WGI; `--external`: IMF FDI) |
| `src/bdi/clean.py` | Sample filter, coverage screens, gap-limited interpolation |
| `src/bdi/index.py` | Two-stage index build with per-pillar sign validity checks |
| `src/bdi/cluster.py` · `plots.py` | Typology + publication figures |
| `notebooks/01–04` | Executed narrative: coverage audit → index + internal validation → typology → external validation |
| `tests/` | Pipeline invariants: determinism, sign conventions, composite rules, survivorship-bias guard |

## Design choices worth noting

- **Start-of-period sample.** Membership = non-high-income in the World Bank
  *historical* classification for calendar 2004 — fixing membership at today's list
  would exclude every country that grew out of the group (survivorship bias in a
  growth study). Chile, Uruguay, Panama, Russia, Romania are correctly *in*.
- **Unbalanced panel by design.** 0 of 135 developing economies have complete
  four-dimension data for 2000–2021; requiring balance silently deletes the poorest
  countries. Explicit inclusion rules at every level instead.
- **Data-driven validity rules, not hand tuning.** Indicators that load against
  their pillar's consensus are dropped and reported (govt/SOE credit vs cost
  efficiency); pillars whose PC1 is not a common factor fall back to equal weights
  (stability: solvency ⊥ liquidity); the composite uses equal pillar weights because
  the pillars demonstrably share no common factor — the stage-2 PCA result is
  reported as a finding, not used as weights.
- **Stated limitations, stated early.** The access pillar is brick-and-mortar
  (mobile money starts ~2010 in IMF FAS — fails the coverage screen by
  construction; Kenya's access score is 0.10 against ~51–56% Findex account
  ownership). Balance-sheet stability did not flag Lebanon's 2019 collapse. Both
  are named extensions, not surprises.

## Data & citations

World Bank **Global Financial Development Database** (September 2022 release, data
through 2021, CC-BY-4.0) · World Bank **Country and Lending Groups** historical
classification (CC-BY-4.0) · IMF **Financial Development Index** via DBnomics
(comparison only). Framework: Čihák, Demirgüç-Kunt, Feyen & Levine (2012).
Index recipe: Svirydzenka (2016), OECD (2008). See `data/README.md` for full
provenance and the snapshot manifest.

## Roadmap

Phase 1 (this repo): the measurement layer ✅. Phase 2: index robustness (factor
analysis, autoencoder, alternative weightings, EM imputation that brings NPLs back),
panel growth regressions with IV/system-GMM, GBM+SHAP threshold discovery, typology
robustness, and the IMF FAS mobile-money access extension.

## Author

Louis A. Grochla — [`CITATION.cff`](CITATION.cff)
