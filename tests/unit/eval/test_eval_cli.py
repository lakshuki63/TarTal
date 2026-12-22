"""`tartal eval` on a temporary folder: tiny hand-built tabs and the real golden lead sheet."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

from typer.testing import CliRunner

from tartal.arrange.arranger import arrange
from tartal.cli import app
from tartal.eval.run import COLUMNS, LEADSHEET_FILE, MONO_COLUMNS
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet

MELODY = [(0, 4, 60), (4, 4, 62), (8, 4, 64), (12, 4, 65)]  # C D E F
AS_TAB = [(0, 4, [(2, 1, "melody")]), (4, 4, [(2, 3, "melody")]), (8, 4, [(1, 0, "melody")])]
F_EVENT = (12, 4, [(1, 1, "melody")])

runner = CliRunner()
GOLDEN_LS = Path(__file__).parents[2] / "golden" / "golden.leadsheet.json"


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_eval_tiny_tabs(tmp_path, tab_of, ls_of):
    tabs, cache = tmp_path / "tabs", tmp_path / "cache"
    tabs.mkdir()
    (cache / "tiny").mkdir(parents=True)
    (cache / "tiny" / LEADSHEET_FILE).write_text(ls_of(MELODY).model_dump_json(), "utf-8")
    easy = tab_of([*AS_TAB, F_EVENT], level=1)
    hard = tab_of([(s, d, [*n, (6, 1, "bass"), (4, 3, "harmony")]) for s, d, n in AS_TAB], level=3)
    (tabs / "T1.level1.tab.json").write_text(easy.model_dump_json(), "utf-8")
    (tabs / "T1.level3.tab.json").write_text(hard.model_dump_json(), "utf-8")
    (tabs / "T1.melody.tab.json").write_text(easy.model_dump_json(), "utf-8")  # skipped
    (tabs / "notes.txt").write_text("ignored", "utf-8")
    sa = tmp_path / "sa.csv"
    sa.write_text("song,sa_hz\nT1,220\n", "utf-8")

    out = tmp_path / "res" / "m.csv"
    r = runner.invoke(
        app,
        ["eval", str(tabs), "--out", str(out), "--cache", str(cache), "--sa-csv", str(sa)],
    )
    assert r.exit_code == 0, r.stdout
    rows = _read(out)
    assert list(rows[0]) == COLUMNS
    assert [(x["song"], x["level"], x["system"]) for x in rows] == [
        ("T1", "1", "tartal"),
        ("T1", "3", "tartal"),
    ]
    assert float(rows[0]["raw_pitch"]) == 1.0
    assert float(rows[1]["raw_pitch"]) == 0.75  # F missing
    assert rows[0]["chord_coverage"] == "nan"
    assert rows[0]["sa_err_cents"] == "nan"  # the tiny lead sheet has no Sa estimate
    mono = _read(tmp_path / "res" / "m.monotonicity.csv")
    assert list(mono[0]) == MONO_COLUMNS
    assert (mono[0]["levels"], float(mono[0]["monotonicity"])) == ("1 3", 1.0)

    r = runner.invoke(
        app, ["eval", str(tabs), "--out", str(out), "--cache", str(cache), "--levels", "3"]
    )
    assert r.exit_code == 0, r.stdout
    assert [x["level"] for x in _read(out)] == ["3"]


def test_eval_golden_arranged_tabs(tmp_path):
    ls = LeadSheet.model_validate_json(GOLDEN_LS.read_text(encoding="utf-8"))
    cache, tabs = tmp_path / "cache" / ls.audio.sha256, tmp_path / "tabs"
    cache.mkdir(parents=True)
    tabs.mkdir()
    shutil.copy(GOLDEN_LS, cache / LEADSHEET_FILE)
    for level in (1, 3, 5):
        tab = arrange(ls, HandProfile(), level, ArrangeOptions(capo=0))
        (tabs / f"golden.level{level}.tab.json").write_text(tab.model_dump_json(), "utf-8")
    out = tmp_path / "m.csv"
    r = runner.invoke(
        app, ["eval", str(tabs), "--out", str(out), "--cache", str(tmp_path / "cache")]
    )
    assert r.exit_code == 0, r.stdout
    rows = _read(out)
    assert len(rows) == 3
    for row in rows:
        assert 0.0 <= float(row["raw_chroma"]) <= 1.0
        assert float(row["raw_pitch"]) <= float(row["raw_chroma"])
        assert 0.0 <= float(row["reach_80"]) <= float(row["reach_100"]) <= float(row["reach_120"])


def test_eval_errors(tmp_path):
    assert runner.invoke(app, ["eval", str(tmp_path / "missing")]).exit_code == 2
    assert runner.invoke(app, ["eval", str(tmp_path)]).exit_code == 1  # no tabs
