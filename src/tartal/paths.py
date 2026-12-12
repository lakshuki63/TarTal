"""Where caches and weights live. Override with TARTAL_CACHE_DIR / TARTAL_DATA_DIR."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def cache_dir() -> Path:
    return Path(os.environ.get("TARTAL_CACHE_DIR", "~/.cache/tartal")).expanduser()


def weights_dir() -> Path:
    return cache_dir() / "weights"


def data_dir() -> Path:
    d = Path(os.environ.get("TARTAL_DATA_DIR", "data"))
    return d if d.is_absolute() else REPO_ROOT / d
