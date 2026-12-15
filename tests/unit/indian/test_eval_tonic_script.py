"""Pure helpers of scripts/eval_tonic.py (annotation reading, Sa parsing); no audio, no models."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "eval_tonic.py"


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("eval_tonic", SCRIPT)
    assert spec is not None and spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_find_tracks_pairs_audio_and_tonic(mod, tmp_path):
    rec = tmp_path / "artist" / "song"
    rec.mkdir(parents=True)
    (rec / "Song.mp3").write_bytes(b"")
    (rec / "Song.ctonic.txt").write_text("146.83\n", encoding="utf-8")
    (rec / "Song.multitrack-vocal.mp3").write_bytes(b"")
    (tmp_path / "lonely.tonic.txt").write_text("200", encoding="utf-8")  # no audio: skipped
    tracks = mod.find_tracks(tmp_path)
    assert tracks == [(rec / "Song.mp3", 146.83)]


def test_read_tonic_errors_on_empty(mod, tmp_path):
    p = tmp_path / "x.tonic.txt"
    p.write_text("none", encoding="utf-8")
    with pytest.raises(ValueError):
        mod.read_tonic(p)


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("C#", (1, None)),
        ("Db", (1, None)),
        ("sa=D", (2, None)),
        ("b", (11, None)),
        ("146.8", (None, 146.8)),
        ("", (None, None)),
    ],
)
def test_parse_sa(mod, text, want):
    assert mod.parse_sa(text) == want


def test_parse_sa_rejects_junk(mod):
    with pytest.raises(ValueError):
        mod.parse_sa("Sa is high")


def test_pc_error(mod):
    assert mod.pc_error(2, 2) == 0
    assert mod.pc_error(1, 2) == -1
    assert mod.pc_error(9, 2) == -5
    assert mod.pc_error(8, 2) == -6
