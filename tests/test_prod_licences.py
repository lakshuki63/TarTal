"""What may ship: every locked runtime package has a notice, nothing research-only gets in."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from tartal.api.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "check_prod_licences", ROOT / "scripts" / "check_prod_licences.py"
)
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

NOTICES = guard.noticed((ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8"))


@pytest.mark.parametrize("extra", ["models-cpu", "models"])
def test_every_locked_package_can_ship(extra):
    packages = guard.locked(ROOT / "uv.lock", extra)
    assert {"torch", "demucs", "fastapi", "huey", "starlette"} <= packages  # the walk works
    assert guard.problems(packages, NOTICES) == []


def test_the_guard_catches_problems():
    notices = {"good": "MIT", "lib": "LGPL-2.1", "nc": "CC BY-NC-SA 4.0", "copyleft": "GPL-3.0"}
    packages = {"good", "lib", "nc", "copyleft", "new", "madmom"}
    assert [p.split(":")[0] for p in guard.problems(packages, notices)] == [
        "madmom",
        "copyleft",
        "nc",
        "new",
    ]


def test_cpu_and_gpu_extras_list_the_same_models():
    import tomllib

    extras = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "optional-dependencies"
    ]
    assert extras["models"] == extras["models-cpu"]


def test_build_context_is_an_allow_list():
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").split("\n")
    rules = [x for x in lines if x and not x.startswith("#")]
    assert rules[0] == "*"
    allowed = {r[1:].split("/")[0] for r in rules if r.startswith("!")}
    assert not allowed & {"data", "notebooks", "paper", "results", "docs", "tests", "tools"}


def test_language_model_is_off_by_default(monkeypatch):
    monkeypatch.delenv("TARTAL_USE_LM", raising=False)
    assert Settings(_env_file=None).use_lm is False
