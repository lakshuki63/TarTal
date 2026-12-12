"""Load YAML configs from `configs/`. Thin I/O layer; hand model and arranger stay pure."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs"


def load_config(name: str, config_dir: Path = CONFIG_DIR) -> dict[str, Any]:
    """Load `configs/<name>.yaml` as a dict."""
    with (config_dir / f"{name}.yaml").open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{name}.yaml must contain a mapping")
    return data


def scale_length_mm(guitar: str, config_dir: Path = CONFIG_DIR) -> float:
    """Default scale length (mm) for a guitar type from configs/guitars.yaml."""
    guitars = load_config("guitars", config_dir)["guitars"]
    if guitar not in guitars:
        raise KeyError(f"unknown guitar {guitar!r}; known: {sorted(guitars)}")
    return float(guitars[guitar]["scale_length_mm"])
