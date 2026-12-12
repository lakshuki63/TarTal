"""Golden test: the real pipeline on the golden clip vs the committed lead sheet.

Clip: ``tests/fixtures/golden.wav`` (owner's own recording) when present, else the
deterministic synthetic song (D-A-Bm-G at 96 bpm), written to a temp folder, never committed.
Regenerate the golden file with ``TARTAL_UPDATE_GOLDEN=1``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import soundfile as sf

from tartal.schema import LeadSheet

pytestmark = [pytest.mark.gpu, pytest.mark.slow]

ROOT = Path(__file__).resolve().parents[2]
CLIP = ROOT / "fixtures" / "golden.wav"
GOLDEN = ROOT / "golden" / "golden.leadsheet.json"


@pytest.fixture(scope="module")
def produced(tmp_path_factory) -> LeadSheet:
    from tartal.listen.pipeline import listen
    from tartal.listen.synth import synthetic_song

    tmp = tmp_path_factory.mktemp("golden")
    clip = CLIP
    if not clip.exists():
        clip = tmp / "synthetic_30s.wav"
        sf.write(str(clip), synthetic_song(30.0, 44100), 44100)
    ls = listen(clip, cache_root=tmp / "cache").leadsheet
    if os.environ.get("TARTAL_UPDATE_GOLDEN") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(ls.model_dump_json(indent=1) + "\n", encoding="utf-8")
    return ls


@pytest.fixture(scope="module")
def golden() -> LeadSheet:
    return LeadSheet.model_validate(json.loads(GOLDEN.read_text(encoding="utf-8")))


def test_melody_matches_within_one_slot(produced, golden):
    got, want = produced.melody.notes, golden.melody.notes
    assert len(got) == len(want)
    for g, w in zip(got, want, strict=True):
        assert g.midi == w.midi, f"note {w.id}: midi {g.midi} != {w.midi}"
        assert abs(g.slot - w.slot) <= 1, f"note {w.id}: slot {g.slot} vs {w.slot}"


def test_chords_and_grid_match(produced, golden):
    assert [c.label for c in produced.chords] == [c.label for c in golden.chords]
    assert produced.meter.beats_per_bar == golden.meter.beats_per_bar
    assert abs(produced.grid.n_slots - golden.grid.n_slots) <= 1


@pytest.mark.skipif(CLIP.exists(), reason="only the synthetic clip has known answers")
def test_synthetic_clip_known_answers(produced):
    labels = [c.label for c in produced.chords if c.label != "N"]
    assert labels[:4] == ["D:maj", "A:maj", "B:min", "G:maj"]
    assert produced.tempo_bpm == pytest.approx(96.0, abs=2.0)
    assert produced.key is not None and produced.tonic is not None
    assert (produced.tonic.pc, produced.key.mode) in {(2, "major"), (11, "minor")}
    melody = [n.midi for n in produced.melody.notes[:8]]
    assert melody == [74, 76, 78, 76, 73, 74, 76, 73]
