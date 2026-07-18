"""Two-stage composite index (IMF FD-Index architecture, with two documented
deviations forced by the data — see below).

Recipe per PHASE1_PLAN.md §3: transform (ln Z) -> winsorize (pooled 5/95)
-> min-max to [0,1] -> orient (1 - x for higher-is-worse) -> within-dimension
PCA with squared-PC1-loading weights -> four [0,1] sub-indices -> composite.
A country-year enters the composite with >= ``min_pillars`` sub-indices
(weights renormalized; ``n_pillars`` flagged).

Deviations, both config-governed and reported in index_report.json:

1. Within a pillar, squared-loading weights are used only when PC1 is a
   genuine common factor (explained variance >= ``pca.min_ev_for_pca_weights``);
   otherwise equal weights (OECD 2008 fallback). In the frozen v1 data only
   stability triggers this: solvency (ln Z) is orthogonal to the
   funding/liquidity axis (si04, si06), so PC1 explains just 47%.

2. The composite uses EQUAL pillar weights. Stage-2 PCA is computed and
   *reported as a finding*: stability loads negatively against
   depth/access/efficiency (the "deep but fragile" pattern), which means the
   pillars share no common factor and squared-loading weights would either
   misweight or silently drop the paper's headline dimension. That
   anti-correlation is evidence for the paper's thesis (single depth proxies
   mismeasure development), not a weighting scheme.

Sign handling: PC1's sign is arbitrary, so it is flipped to make the loading
sum positive before validity checks. Indicators are oriented before PCA, so
within a pillar all loadings should share a sign; a violator is DROPPED and
reported (never sign-forced). The composite is asserted to correlate
positively with the depth pillar.
"""

import json

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA

from bdi import ROOT, load_config
from bdi.clean import indicator_columns

PROCESSED = ROOT / "data" / "processed"


def winsorize(s: pd.Series, lo: float, hi: float) -> pd.Series:
    return s.clip(s.quantile(lo), s.quantile(hi))


def minmax(s: pd.Series) -> pd.Series:
    return (s - s.min()) / (s.max() - s.min())


def prepare(panel: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Transform -> winsorize -> normalize -> orient, pooled over the sample."""
    lo, hi = cfg["winsorize"]
    out = panel.copy()
    for series in cfg["indicators"].values():
        for short, spec in series.items():
            x = out[short]
            if spec.get("transform") == "log":
                # ln(Z), Laeven-Levine convention. Rare nonpositive Z-scores
                # (1 of 1,948 here) are clipped to the smallest positive value
                # rather than shifting the whole series; winsorization then
                # handles the tail.
                x = np.log(x.clip(lower=x[x > 0].min()))
            x = minmax(winsorize(x, lo, hi))
            if spec["orient"] == -1:
                x = 1.0 - x
            out[short] = x
    return out


def pc1_analysis(df: pd.DataFrame, cols: list[str], label: str, drop_violators: bool) -> dict:
    """Sign-corrected PC1 loadings + explained variance on complete rows.

    With ``drop_violators``, indicators loading against the pillar consensus
    are removed one at a time (mixed signs on oriented inputs mean the
    indicator does not belong in the pillar).
    """
    dropped = {}
    cols = list(cols)
    while True:
        complete = df.dropna(subset=cols)
        pca = PCA(n_components=1, random_state=0)
        pca.fit(complete[cols])
        loadings = pd.Series(pca.components_[0], index=cols)
        if loadings.sum() < 0:  # PC1 sign is arbitrary; make the sum positive
            loadings = -loadings
        violators = loadings[loadings < 0]
        if violators.empty or not drop_violators:
            break
        worst = violators.idxmin()
        dropped[worst] = round(float(loadings[worst]), 4)
        print(f"index: {label}: dropping sign-violator {worst} (loading {loadings[worst]:.3f})")
        cols.remove(worst)
        if len(cols) < 2:
            raise ValueError(f"{label}: fewer than 2 indicators left after sign screening")
    return {
        "loadings": {k: round(float(v), 4) for k, v in loadings.items()},
        "explained_variance_share": round(float(pca.explained_variance_ratio_[0]), 4),
        "n_rows": int(len(complete)),
        "dropped_sign_violators": dropped,
    }


def pillar_weights(rep: dict, min_ev: float, label: str) -> tuple[dict, str]:
    """Squared-loading weights if PC1 is a common factor, else equal weights."""
    loadings = pd.Series(rep["loadings"])
    if rep["explained_variance_share"] >= min_ev:
        return (loadings**2 / (loadings**2).sum()).to_dict(), "pca_squared_loadings"
    print(
        f"index: {label}: PC1 EV {rep['explained_variance_share']:.0%} < {min_ev:.0%}"
        " -> equal weights (no common factor)"
    )
    return {c: 1.0 / len(loadings) for c in loadings.index}, "equal (PC1 EV below threshold)"


def build_index(panel: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    dims = indicator_columns(cfg)
    prepared = prepare(panel, cfg)
    out = panel[["iso3", "country", "year", "income04"]].copy()
    min_ev = cfg["pca"]["min_ev_for_pca_weights"]
    reports = {}

    for dim, cols in dims.items():
        rep = pc1_analysis(prepared, cols, dim, drop_violators=True)
        weights, method = pillar_weights(rep, min_ev, dim)
        rep["weights"], rep["weighting"] = {k: round(v, 4) for k, v in weights.items()}, method
        reports[dim] = rep
        used = list(weights)
        score = prepared[used].mul(pd.Series(weights)).sum(axis=1)
        score[prepared[used].isna().any(axis=1)] = np.nan  # complete rows only
        out[dim] = minmax(score)

    # Stage 2: equal pillar weights; PCA reported as a finding, never used
    # to weight (see module docstring, deviation 2).
    pillars = list(dims)
    stage2 = pc1_analysis(out, pillars, "composite", drop_violators=False)
    stage2["weighting"] = "equal (pillars share no common factor; PCA loadings are a finding)"
    stage2["weights"] = {p: 0.25 for p in pillars}
    reports["composite"] = stage2

    present = out[pillars].notna()
    out["n_pillars"] = present.sum(axis=1)
    score = out[pillars].mean(axis=1, skipna=True)  # equal weights, renormalized over present
    score[out.n_pillars < cfg["composite"]["min_pillars"]] = np.nan
    out["bdi"] = minmax(score)

    assert out["bdi"].corr(out["depth"]) > 0, "composite must correlate positively with depth"
    assert out.loc[out.bdi.notna(), "n_pillars"].min() >= cfg["composite"]["min_pillars"]
    return out, reports


def main() -> None:
    cfg = load_config()
    panel = pd.read_parquet(ROOT / "data" / "interim" / "panel.parquet")
    out, reports = build_index(panel, cfg)

    PROCESSED.mkdir(parents=True, exist_ok=True)
    out.to_parquet(PROCESSED / "bdi_panel.parquet", index=False)
    # CSV rounded so CI's cross-platform rebuild diff is not defeated by
    # last-bit BLAS float differences.
    out.round(6).to_csv(PROCESSED / "bdi_panel.csv", index=False)
    (PROCESSED / "index_report.json").write_text(json.dumps(reports, indent=2) + "\n")

    n, n_countries = out.bdi.notna().sum(), out.loc[out.bdi.notna(), "iso3"].nunique()
    print(f"index: composite for {n} country-years, {n_countries} countries")
    for dim, rep in reports.items():
        print(
            f"  {dim}: EV {rep['explained_variance_share']:.0%}, "
            f"{rep['weighting']}, weights {rep['weights']}"
        )


if __name__ == "__main__":
    main()
