"""Config invariants the whole pipeline relies on."""

from bdi import load_config


def test_config_structure():
    cfg = load_config()
    assert isinstance(cfg["seed"], int)
    assert cfg["sample"]["classification_year"] == 2004
    assert set(cfg["sample"]["income_groups"]) == {"L", "LM", "UM"}
    assert cfg["window"]["index_start"] >= 2004  # access pillar does not exist earlier
    assert cfg["composite"]["min_pillars"] in (3, 4)

    dims = cfg["indicators"]
    assert set(dims) == {"depth", "access", "efficiency", "stability"}
    for dim, series in dims.items():
        for short, spec in series.items():
            assert spec["code"].startswith("GFDD."), (dim, short)
            assert spec["orient"] in (1, -1), (dim, short)

    # Reviewer-caught invariants that must never regress silently:
    assert dims["stability"]["si04"]["orient"] == -1  # credit/deposits = funding fragility
    assert dims["stability"]["si01"].get("transform") == "log"  # ln(Z-score)
    assert "ei05" not in dims["efficiency"]  # ROA excluded from cost-efficiency pillar
    assert dims["depth"]["di01"].get("anchor") is True  # composite sign anchor exists
