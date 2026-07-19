"""Pipeline invariants, run offline against the committed snapshots."""

import numpy as np
import pandas as pd
import pytest

from bdi import load_config
from bdi.clean import build_panel, interpolate_short_gaps
from bdi.index import build_index


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def panel(cfg):
    return build_panel(cfg)


@pytest.fixture(scope="module")
def result(panel, cfg):
    return build_index(panel, cfg)


def test_interpolation_fills_short_internal_gaps_only():
    s = pd.Series([np.nan, 1.0, np.nan, np.nan, 4.0, np.nan, np.nan, np.nan, 8.0, np.nan])
    out = interpolate_short_gaps(s, max_gap=2)
    assert out[2] == 2.0 and out[3] == 3.0  # 2-gap filled linearly
    assert out[5:8].isna().all()  # 3-gap untouched
    assert np.isnan(out[0]) and np.isnan(out[9])  # edges never extrapolated


def test_sample_rule(panel, cfg):
    assert set(panel.income04.unique()) <= set(cfg["sample"]["income_groups"])
    # Survivorship-bias guard: countries that later graduated to high income
    # must be IN the start-of-period sample.
    assert {"CHL", "URY", "PAN", "RUS", "ROU"} <= set(panel.iso3.unique())


def test_index_invariants(result, cfg):
    out, reports = result
    pillars = ["depth", "access", "efficiency", "stability"]

    for dim in pillars + ["composite"]:
        weights = reports[dim]["weights"]  # rounded to 4 d.p. for the report
        assert abs(sum(weights.values()) - 1.0) < 1e-3
        # Sign-corrected within-pillar loadings share a sign (violators dropped).
        if dim != "composite":
            assert all(v >= 0 for v in reports[dim]["loadings"].values())

    scored = out[out.bdi.notna()]
    assert scored.n_pillars.min() >= cfg["composite"]["min_pillars"]
    assert out.bdi.corr(out.depth) > 0
    for col in pillars + ["bdi"]:
        assert out[col].min() >= 0 and out[col].max() <= 1


def test_known_findings_are_stable(result):
    """The two data-driven structure findings the docs describe. If either
    changes after a data refresh, the docs and plan must be revisited."""
    _, reports = result
    assert "ei08" in reports["efficiency"]["dropped_sign_violators"]
    assert reports["stability"]["weighting"].startswith("equal")
    assert reports["composite"]["loadings"]["stability"] < 0  # deep-but-fragile


def test_composite_renormalization(result, cfg):
    """The >=3-pillar rule: bdi must equal the min-max of the mean over
    PRESENT pillars — a NaN->0 divide-by-4 regression passes every other
    invariant while shifting scores by up to 0.16, so check it directly."""
    out, _ = result
    pillars = ["depth", "access", "efficiency", "stability"]
    expected = out[pillars].mean(axis=1, skipna=True)
    expected[out.n_pillars < cfg["composite"]["min_pillars"]] = np.nan
    expected = (expected - expected.min()) / (expected.max() - expected.min())
    assert np.allclose(out.bdi.dropna(), expected.dropna())
    assert (out.n_pillars == 3).sum() > 0  # the rule is actually exercised


def test_determinism(panel, cfg):
    a, _ = build_index(panel, cfg)
    b, _ = build_index(panel, cfg)
    pd.testing.assert_frame_equal(a, b)
