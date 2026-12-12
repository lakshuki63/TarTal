"""Licence guard (02-risks §1): research-only packages must never be installed or locked."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = ["madmom", "muscriptor"]


@pytest.mark.parametrize("pkg", FORBIDDEN)
def test_forbidden_package_not_importable(pkg):
    assert importlib.util.find_spec(pkg) is None, f"{pkg} is installed; it must never be"


@pytest.mark.parametrize("fname", ["pyproject.toml", "uv.lock"])
def test_forbidden_package_not_declared(fname):
    path = ROOT / fname
    if not path.exists():
        pytest.skip(f"{fname} missing")
    text = path.read_text(encoding="utf-8").lower()
    for pkg in FORBIDDEN:
        assert not re.search(rf'name = "{pkg}"|"{pkg}[<>=~ ;"]', text), f"{pkg} in {fname}"


def test_no_saraga_or_dadagp_in_repo():
    bad = [
        p
        for p in ROOT.rglob("*")
        if ".git" not in p.parts
        and ".venv" not in p.parts
        and "data" not in p.parts
        and re.search(r"saraga|dadagp", p.name, re.I)
    ]
    assert bad == [], f"dataset files outside data/: {bad}"
