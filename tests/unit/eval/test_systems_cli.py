"""``tartal arrange --system/--alternative`` and the full-mix note cache (fake transcriber)."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from tartal.cli import app
from tartal.eval.run import evaluate
from tartal.listen import fullmix
from tartal.schema import LeadSheet, TabIR

ROOT = Path(__file__).parents[2]
GOLDEN_LS, GOLDEN_WAV = ROOT / "golden" / "golden.leadsheet.json", ROOT / "fixtures" / "golden.wav"
NOTES = np.array([[1.0, 1.5, 64.0, 0.5], [1.0, 1.5, 48.0, 0.5], [2.0, 2.5, 67.0, 0.5]])
runner = CliRunner()


def _arrange(out: Path, *args: str):
    return runner.invoke(app, ["arrange", str(GOLDEN_LS), "--level", "3", "--out", str(out), *args])


def test_fullmix_is_transcribed_once_and_the_wav_removed(tmp_path) -> None:
    seen: list[Path] = []

    def fake(wav: Path) -> dict[str, np.ndarray]:
        assert wav.exists()
        seen.append(wav)
        return {"notes": NOTES}

    for _ in range(2):
        sha, notes = fullmix.fullmix_notes(GOLDEN_WAV, tmp_path, fake)
        assert np.array_equal(notes, NOTES)
    assert len(seen) == 1 and not seen[0].exists()
    cached = fullmix.cached_fullmix_notes(sha, tmp_path)
    assert cached is not None and np.array_equal(cached, NOTES)
    assert fullmix.cached_fullmix_notes("other", tmp_path) is None


def test_every_system_writes_a_tab_the_metrics_accept(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(fullmix, "cached_fullmix_notes", lambda sha: NOTES)
    ls = LeadSheet.model_validate_json(GOLDEN_LS.read_text(encoding="utf-8"))
    for system in ("full", "chords", "naive", "nohand"):
        out = tmp_path / f"{system}.json"
        r = _arrange(out, "--system", system, "--no-capo-search")
        assert r.exit_code == 0, r.stdout
        tab = TabIR.model_validate_json(out.read_text(encoding="utf-8"))
        assert tab.capo == 0 and tab.summary.capo_costs is None
        assert evaluate(tab, ls, song="golden", system=system)["system"] == system


def test_alternative_differs_only_in_its_section(tmp_path) -> None:
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    assert _arrange(a, "--capo", "0").exit_code == 0
    r = _arrange(b, "--capo", "0", "--alternative", "1", "--section", "P2")
    assert r.exit_code == 0, r.stdout
    best, other = (TabIR.model_validate_json(p.read_text(encoding="utf-8")) for p in (a, b))
    changed = {
        x.section for x, y in zip(best.bars, other.bars, strict=True) if x.events != y.events
    }
    assert "P2" in changed
    notes = [
        [[n.fret for n in e.notes] for bar in t.bars if bar.section != "P2" for e in bar.events]
        for t in (best, other)
    ]
    assert notes[0] == notes[1]


@pytest.mark.parametrize(
    "args",
    [
        ["--system", "magic"],
        ["--system", "chords", "--alternative", "1"],
        ["--section", "P1"],
        ["--alternative", "1", "--section", "P99", "--capo", "0"],
        ["--no-capo-search", "--capo", "3"],
    ],
)
def test_bad_options_exit_2(tmp_path, args) -> None:
    assert _arrange(tmp_path / "x.json", *args).exit_code == 2


def test_naive_needs_the_right_audio(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(fullmix, "cached_fullmix_notes", lambda sha: None)
    r = _arrange(tmp_path / "x.json", "--system", "naive")
    assert r.exit_code == 2 and "--audio" in r.stdout
    wrong = tmp_path / "wrong.wav"
    shutil.copy(GOLDEN_LS, wrong)
    r = _arrange(tmp_path / "x.json", "--system", "naive", "--audio", str(wrong))
    assert r.exit_code == 2 and "not the song" in r.stdout
