"""Build the analysis panel: sample filter, screens, gap-limited interpolation.

Reads only the committed snapshots named in config.yaml. Output:
``data/interim/panel.parquet`` — the frozen-indicator panel for the index
window, with OGHIST-2004 income groups attached.
"""

import sys

import pandas as pd

from bdi import ROOT, load_config

INTERIM = ROOT / "data" / "interim"


def indicator_columns(cfg: dict) -> dict[str, list[str]]:
    """Frozen indicator short-codes per dimension, in config order."""
    return {dim: list(series) for dim, series in cfg["indicators"].items()}


def dev_sample(cfg: dict) -> pd.DataFrame:
    """OGHIST classification for the config year, non-high-income only."""
    oghist = pd.read_parquet(ROOT / cfg["snapshots"]["oghist"])
    cls = oghist[
        (oghist.calendar_year == cfg["sample"]["classification_year"])
        & oghist.income.isin(cfg["sample"]["income_groups"])
    ]
    return cls[["iso3", "income"]].rename(columns={"income": "income04"})


def interpolate_short_gaps(s: pd.Series, max_gap: int) -> pd.Series:
    """Linearly fill internal NaN runs of length <= max_gap; leave longer runs
    and edges untouched. (pandas' ``limit=`` would partially fill long runs.)"""
    filled = s.interpolate(limit_area="inside")
    isna = s.isna()
    run_id = (~isna).cumsum()
    run_len = isna.groupby(run_id).transform("sum")
    keep = ~isna | (run_len <= max_gap)
    return filled.where(keep, s)


def build_panel(cfg: dict) -> pd.DataFrame:
    gfdd = pd.read_parquet(ROOT / cfg["snapshots"]["gfdd"])
    sample = dev_sample(cfg)
    dims = indicator_columns(cfg)
    cols = [c for series in dims.values() for c in series]

    y0, y1 = cfg["window"]["index_start"], cfg["window"]["pull_end"]
    panel = (
        gfdd[(gfdd.year >= y0) & (gfdd.year <= y1)]
        .merge(sample, on="iso3", how="inner")[["iso3", "country", "year", "income04"] + cols]
        .sort_values(["iso3", "year"])
        .reset_index(drop=True)
    )

    # Interpolation counts rows, not calendar years; a missing year row would
    # silently bridge longer gaps, so demand a complete year grid first.
    n_years = y1 - y0 + 1
    assert (panel.groupby("iso3").year.count() == n_years).all(), "panel year grid incomplete"
    max_gap = cfg["screens"]["max_gap_years"]
    panel[cols] = panel.groupby("iso3", group_keys=False)[cols].transform(
        lambda s: interpolate_short_gaps(s, max_gap)
    )

    # Country screen: >= N years with the depth pillar complete.
    depth_ok = panel.dropna(subset=dims["depth"]).groupby("iso3").size()
    keep = set(depth_ok[depth_ok >= cfg["screens"]["min_country_depth_years"]].index)
    dropped = sorted(set(panel.iso3.unique()) - keep)
    if dropped:
        print(
            f"clean: country screen dropped {len(dropped)}: {', '.join(dropped)}", file=sys.stderr
        )
    return panel[panel.iso3.isin(keep)].reset_index(drop=True)


def main() -> None:
    cfg = load_config()
    panel = build_panel(cfg)
    INTERIM.mkdir(parents=True, exist_ok=True)
    out = INTERIM / "panel.parquet"
    panel.to_parquet(out, index=False)
    print(
        f"clean: {panel.iso3.nunique()} countries, {len(panel)} country-years "
        f"({cfg['window']['index_start']}-{cfg['window']['pull_end']}) -> {out.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
