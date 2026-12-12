from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_fit_fitts_script(tmp_path):
    rows = ["D_mm,W_mm,time_s"]
    for d in (5, 30, 90, 160):
        for w in (18, 32):
            rows.append(f"{d},{w},{0.1 + 0.12 * math.log2(1 + d / w)}")
    csv = tmp_path / "moves.csv"
    csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
    a, b = load("fit_fitts").main(str(csv))
    assert a == pytest.approx(0.1)
    assert b == pytest.approx(0.12)


def test_span_table_script(tmp_path):
    out = tmp_path / "span.csv"
    load("span_table").main(out)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("low_fret,high_fret")
    assert lines[1].split(",")[:2] == ["1", "5"]
    assert len(lines) == 13
