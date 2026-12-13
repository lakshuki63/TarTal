"""listen() end to end with fake models: schema, caching, progress, vocal fallback. CPU only."""

from __future__ import annotations

import time
from collections import Counter
from pathlib import Path
from typing import ClassVar

import numpy as np
import pytest
import soundfile as sf

from tartal.listen.pipeline import ModelBackend, listen
from tartal.schema import LeadSheet

DUR = 20.0  # s; 120 bpm 4/4 -> 10 bars -> sections P1 (8 bars) + P2 (2 bars)
MELODY = [62, 64, 66, 67, 69, 71, 73, 74]  # D major, one note per beat


class FakeBackend:
    versions: ClassVar[dict[str, str]] = dict(ModelBackend.versions)

    def __init__(
        self, vocals_silent: bool = False, voiced_until: float = 16.0, instrument: str = "other"
    ) -> None:
        self.calls: Counter[str] = Counter()
        self.vocals_silent = vocals_silent
        self.voiced_until = voiced_until
        self.instrument = instrument

    def separate(self, stereo, sr, device):
        self.calls["separate"] += 1
        n = len(stereo)
        t = np.arange(n) / sr
        tone = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        stems = {k: np.zeros(n, np.float32) for k in ("drums", "bass", "other", "guitar", "piano")}
        stems[self.instrument] = tone
        stems["vocals"] = np.zeros(n, np.float32) if self.vocals_silent else tone
        return stems

    def beats(self, mono, device):
        self.calls["beats"] += 1
        b = np.arange(0.0, DUR, 0.5)
        return {"beats": b, "downbeats": b[::4]}

    def pitch(self, mono, device):
        self.calls["pitch"] += 1
        t = np.arange(0, DUR, 0.01)
        midi = np.array([MELODY[int(x / 0.5) % len(MELODY)] for x in t], dtype=float)
        hz = 440.0 * 2 ** ((midi - 69) / 12)
        conf = np.where(t < self.voiced_until, 0.9, 0.0)
        conf[(t % 0.5) > 0.45] = 0.0  # short gap between notes
        return {"cents": 1200 * np.log2(hz / 10.0), "conf": conf}

    def chroma(self, mono):
        self.calls["chroma"] += 1
        t = np.arange(0, DUR, 0.1)
        c = np.zeros((len(t), 12))
        c[:, [2, 4, 6, 7, 9, 11, 1]] = [3, 1, 1.5, 1, 2.5, 1, 0.8]
        return {"chroma": c, "t": t}

    def chords(self, mono, device):
        self.calls["chords"] += 1
        labels = ["D:maj", "A:maj", "B:min", "G:maj"]
        return [[2.0 * k, 2.0 * (k + 1), labels[k % 4]] for k in range(int(DUR / 2))]

    def transcribe(self, wav_path: Path):
        self.calls[f"transcribe:{wav_path.name.split('@')[0]}"] += 1
        if wav_path.name.startswith("bass"):
            rows = [[2.0 * k, 2.0 * k + 1.0, 38, 0.7] for k in range(10)]
        else:
            rows = [[16.0 + 0.5 * k, 16.4 + 0.5 * k, 70 + k % 2, 0.6] for k in range(8)]
        return {"notes": np.array(rows, dtype=float)}


@pytest.fixture
def song(tmp_path):
    p = tmp_path / "song.wav"
    sf.write(str(p), np.zeros(int(DUR * 8000), np.float32) + 0.01, 8000)
    return p


def run(song, tmp_path, backend, **kw):
    return listen(song, cache_root=tmp_path / "cache", backend=backend, device="cpu", **kw)


def test_writes_a_valid_lead_sheet(song, tmp_path):
    res = run(song, tmp_path, FakeBackend())
    ls = LeadSheet.model_validate_json(res.path.read_text(encoding="utf-8"))
    assert res.path.name == "leadsheet@1.0.json"
    assert res.path.parent.name == ls.audio.sha256
    assert ls.meter.beats_per_bar == 4
    assert ls.tempo_bpm == pytest.approx(120.0)
    assert ls.grid.n_slots == 160
    assert [n.midi for n in ls.melody.notes[:8]] == MELODY
    assert [n.slot for n in ls.melody.notes[:4]] == [0, 4, 8, 12]
    assert [c.label for c in ls.chords[:4]] == ["D:maj", "A:maj", "B:min", "G:maj"]
    assert ls.chords[1].slot == 16
    assert all(b.midi == 38 for b in ls.bass) and ls.bass[1].slot == 16
    assert [s.id for s in ls.sections] == ["P1", "P2"]
    assert ls.tonic is not None and ls.tonic.pc == 2
    assert ls.key is not None and ls.key.mode == "major"
    assert set(ls.provenance.models) >= {"demucs", "beats", "pitch", "chords", "bass", "tartal"}


def test_second_run_is_a_fast_cache_hit(song, tmp_path):
    first = FakeBackend()
    run(song, tmp_path, first)
    second = FakeBackend()
    t0 = time.perf_counter()
    res = run(song, tmp_path, second)
    assert time.perf_counter() - t0 < 2.0
    assert res.cached
    assert not second.calls


def test_force_reruns_only_that_step(song, tmp_path):
    run(song, tmp_path, FakeBackend())
    again = FakeBackend()
    res = run(song, tmp_path, again, force=["chords"])
    assert not res.cached
    assert dict(again.calls) == {"chords": 1}


def test_lost_lead_sheet_rebuilds_from_step_cache(song, tmp_path):
    res = run(song, tmp_path, FakeBackend())
    res.path.unlink()
    again = FakeBackend()
    run(song, tmp_path, again)
    assert not again.calls
    assert res.path.exists()


def test_version_change_reruns_the_step(song, tmp_path):
    run(song, tmp_path, FakeBackend())
    again = FakeBackend()
    again.versions = FakeBackend.versions | {"chords": "chord_recognition-new"}
    run(song, tmp_path, again)
    assert dict(again.calls) == {"chords": 1}


def test_progress_rises_to_one(song, tmp_path):
    seen: list[tuple[str, float]] = []
    run(song, tmp_path, FakeBackend(), on_progress=lambda s, f: seen.append((s, f)))
    fractions = [f for _, f in seen]
    assert fractions == sorted(fractions)
    assert seen[-1] == ("done", 1.0)
    assert {"separate", "beats", "melody", "chords", "bass"} <= {s for s, _ in seen}


def test_unvoiced_section_falls_back_to_basic_pitch_on_other(song, tmp_path):
    backend = FakeBackend()
    ls = run(song, tmp_path, backend).leadsheet
    assert ls.melody.source_by_section == {"P1": "vocals", "P2": "basic_pitch:other"}
    assert backend.calls["transcribe:other"] == 1
    late = [n for n in ls.melody.notes if n.slot >= 128]
    assert late and {n.midi for n in late} <= {70, 71}
    assert any("Basic Pitch" in w for w in ls.warnings)


def test_fully_voiced_song_never_runs_the_fallback(song, tmp_path):
    backend = FakeBackend(voiced_until=DUR)
    ls = run(song, tmp_path, backend).leadsheet
    assert set(ls.melody.source_by_section.values()) == {"vocals"}
    assert backend.calls["transcribe:other"] == 0


def test_silent_vocals_use_basic_pitch_on_the_instrument_stem(song, tmp_path):
    ls = run(song, tmp_path, FakeBackend(vocals_silent=True, voiced_until=DUR)).leadsheet
    assert set(ls.melody.source_by_section.values()) == {"basic_pitch:other"}
    assert any("near-silent" in w for w in ls.warnings)
    assert {n.midi for n in ls.melody.notes} <= {70, 71}


def test_unknown_force_step_rejected(song, tmp_path):
    with pytest.raises(ValueError, match="unknown step"):
        run(song, tmp_path, FakeBackend(), force=["demucs"])


def test_solo_piano_uses_the_piano_stem_and_its_fallback(song, tmp_path):
    backend = FakeBackend(vocals_silent=True, instrument="piano")
    ls = run(song, tmp_path, backend).leadsheet
    assert ls.melody.source_by_section == {"P1": "basic_pitch:piano", "P2": "basic_pitch:piano"}
    assert backend.calls["transcribe:piano"] == 1
    assert any("'piano' stem" in w for w in ls.warnings)


def test_meter_override_is_used_and_part_of_the_cache_key(song, tmp_path):
    backend = FakeBackend()
    three = run(song, tmp_path, backend, beats_per_bar=3)
    assert three.leadsheet.meter.beats_per_bar == 3
    assert three.leadsheet.provenance.models["meter"] == "3"
    auto = run(song, tmp_path, backend)
    assert not auto.cached and auto.leadsheet.meter.beats_per_bar == 4
    assert backend.calls["beats"] == 1  # only the assembly reran


def test_meter_override_out_of_range_rejected(song, tmp_path):
    with pytest.raises(ValueError, match="beats_per_bar"):
        run(song, tmp_path, FakeBackend(), beats_per_bar=1)


class RubatoPiano(FakeBackend):
    """Solo piano in 3/8 (bars of 1.2 s, 16ths of 0.2 s): Beat This! finds the bar lines but
    only one beat in every other bar; the left hand (45/52/57) plays in the right hand's
    rests, and one right-hand note slips an octave up."""

    BARS = np.arange(0.0, DUR, 1.2)

    def __init__(self) -> None:
        super().__init__(vocals_silent=True, voiced_until=DUR, instrument="piano")

    def beats(self, mono, device):
        self.calls["beats"] += 1
        inner = (self.BARS[:-1:2] + self.BARS[1::2]) / 2
        return {"beats": np.sort(np.r_[self.BARS, inner]), "downbeats": self.BARS}

    def transcribe(self, wav_path: Path):
        if wav_path.name.startswith("bass"):
            return super().transcribe(wav_path)
        self.calls[f"transcribe:{wav_path.name.split('@')[0]}"] += 1
        rows = []
        for b, t0 in enumerate(self.BARS):
            for k, m in enumerate((76, 75, 76, 71, 74, 72)):
                if b == 3 and k == 2:
                    m = 88  # octave slip
                if b % 2 and k >= 3:
                    m = (45, 52, 57)[k - 3]  # right hand rests, left hand plays
                rows.append([t0 + 0.2 * k, t0 + 0.2 * k + 0.18, m, 0.6])
            rows.append([t0, t0 + 0.5, 45, 0.5])
        return {"notes": np.array(rows, dtype=float)}


def test_rubato_solo_piano_gets_its_meter_right_hand_and_octaves_back(song, tmp_path):
    ls = run(song, tmp_path, RubatoPiano()).leadsheet
    assert ls.meter.beats_per_bar == 3
    downs = [b.t for b in ls.beats if b.downbeat]
    assert downs[:5] == pytest.approx(list(RubatoPiano.BARS[:5]))
    midi = [n.midi for n in ls.melody.notes]
    assert min(midi) >= 71  # no left-hand note
    assert 88 not in midi and 76 in midi
    assert any("irregular beats" in w for w in ls.warnings)
    assert any("two registers" in w for w in ls.warnings)


def test_vocal_song_beats_untouched(song, tmp_path):
    ls = run(song, tmp_path, FakeBackend()).leadsheet
    assert not any("irregular" in w or "registers" in w for w in ls.warnings)
