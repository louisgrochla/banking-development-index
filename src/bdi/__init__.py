"""Banking development index: data-driven multidimensional measurement of
banking-sector development in developing economies."""

from pathlib import Path

import yaml

# Repo root = two levels up from this file's parent (src/bdi/ -> src/ -> root).
ROOT = Path(__file__).resolve().parents[2]


def load_config() -> dict:
    with open(ROOT / "config.yaml") as f:
        return yaml.safe_load(f)
