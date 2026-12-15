"""listen() in Indian mode with fake models: Sa, raga, drone, gamak ornaments, tala. CPU only."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import ClassVar

import numpy as np
import pytest
import soundfile as sf

from tartal.indian.tonic import cents_error
from tartal.listen.pipeline import ModelBackend, listen

DUR = 20.0
SA_HZ = 146.83 * 2 ** (-20 / 1200)  # D3, singer 20 cents flat


def pitch_curve(t: np.ndarray) -> np.ndarray:
    """Cents (MIDI * 100) of a 4-s phrase repeated: Sa held, meend Sa->Re, Pa with gamak."""
    off = -20.0
    x = t % 4.0
    c = np.full(len(t), 6200.0 + off)  # D4 = Sa
    glide = (x >= 1.0) & (x < 1.2)
    c[glide] = 6200 + off + 200 * (x[glide] - 1.0) / 0.2
    c[(x >= 1.2) & (x < 2.0)] = 6400 + off  # Re
    pa = (x >= 2.0) & (x < 3.5)
    c[pa] = 6900 + off + 60 * np.sin(2 * np.pi * 6.0 * (x[pa] - 2.0))  # Pa with 6 Hz gamak
    return c


class TanpuraBackend:
    """A drone song: no chords, held Sa/Pa in the chroma, a vocal line with meend and gamak."""

    versions: ClassVar[dict[str, str]] = dict(ModelBackend.versions)

    def __init__(self, chords_ok: bool = False) -> None:
        self.calls: Counter[str] = Counter()
        self.chords_ok = chords_ok

    def separate(self, stereo, sr, device):
        n = len(stereo)
        tone = (0.2 * np.sin(2 * np.pi * 220 * np.arange(n) / sr)).astype(np.float32)
        stems = {k: np.zeros(n, np.float32) for k in ("drums", "bass", "other", "guitar", "piano")}
        stems["vocals"] = tone
        stems["other"] = tone
        return stems

    def beats(self, mono, device):
        b = np.arange(0.0, DUR, 0.5)
        return {"beats": b, "downbeats": b[::4]}

    def pitch(self, mono, device):
        t = np.arange(0, DUR, 0.01)
        cents_midi = pitch_curve(t)
        hz = 440.0 * 2 ** ((cents_midi / 100 - 69) / 12)
        conf = np.where((t % 4.0) < 3.7, 0.9, 0.0)
        return {"cents": 1200 * np.log2(hz / 10.0), "conf": conf}

    def chroma(self, mono):
        t = np.arange(0, DUR, 0.1)
        c = np.full((len(t), 12), 0.1)
        c[:, 2], c[:, 9] = 1.0, 0.7  # tanpura: Sa (D) and Pa (A)
        c[np.arange(len(t)), (np.arange(len(t)) * 5) % 12] += 0.4  # the moving voice
        return {"chroma": c, "t": t}

    def chords(self, mono, device):
        if self.chords_ok:
            labels = ["D:maj", "A:maj", "B:min", "G:maj"]
            return [[2.0 * k, 2.0 * (k + 1), labels[k % 4]] for k in range(int(DUR / 2))]
        return [[0.0, DUR, "N"]]

    def transcribe(self, wav_path: Path):
        if wav_path.name.startswith("bass"):
            return {"notes": np.array([[2.0 * k, 2.0 * k + 1.5, 38, 0.7] for k in range(10)])}
        return {"notes": np.zeros((0, 4))}


@pytest.fixture
def song(tmp_path):
    p = tmp_path / "song.wav"
    sf.write(str(p), np.zeros(int(DUR * 8000), np.float32) + 0.01, 8000)
    return p


def run(song, tmp_path, backend, **kw):
    return listen(song, cache_root=tmp_path / "cache", backend=backend, device="cpu", **kw)


def test_auto_turns_indian_mode_on_for_a_drone_song(song, tmp_path):
    ls = run(song, tmp_path, TanpuraBackend()).leadsheet
    assert ls.tonic is not None and ls.tonic.pc == 2
    assert abs(cents_error(ls.tonic.hz, SA_HZ)) <= 20
    assert ls.key is not None and ls.key.mode == "raga"
    assert ls.key.allowed_pcs[0] == 2 and {4, 9} <= set(ls.key.allowed_pcs)
    assert ls.drone and ls.drone[0].start_slot == 0
    assert any("indian mode (auto" in w for w in ls.warnings)
    kinds = Counter(n.ornament.type for n in ls.melody.notes if n.ornament is not None)
    assert kinds["slide"] >= 3 and kinds["vibrato"] >= 3
    slide = next(n for n in ls.melody.notes if n.ornament and n.ornament.type == "slide")
    assert slide.midi == 62 and slide.ornament.to_midi == 64
    assert {n.midi for n in ls.melody.notes} == {62, 64, 69}  # Sa grid: no flat-singer slips


def test_off_keeps_the_generic_lead_sheet(song, tmp_path):
    ls = run(song, tmp_path, TanpuraBackend(), indian_mode="off").leadsheet
    assert ls.drone == [] and ls.key is not None and ls.key.mode != "raga"
    assert all(n.ornament is None for n in ls.melody.notes)
    assert ls.provenance.models["indian"].endswith(":off")


def test_auto_stays_off_when_chords_are_clear(song, tmp_path):
    ls = run(song, tmp_path, TanpuraBackend(chords_ok=True)).leadsheet
    assert ls.drone == [] and ls.key.mode != "raga"


def test_on_forces_indian_mode_with_chords(song, tmp_path):
    ls = run(song, tmp_path, TanpuraBackend(chords_ok=True), indian_mode="on").leadsheet
    assert ls.key.mode == "raga" and ls.tonic.pc == 2 and ls.drone == []


def test_tala_regroups_beats_from_sam(song, tmp_path):
    ls = run(song, tmp_path, TanpuraBackend(), tala="dadra", sam_beat=2).leadsheet
    assert ls.meter.beats_per_bar == 3 and ls.meter.tala == "dadra" and ls.meter.sam_beat == 2
    assert ls.beats[0].t == pytest.approx(1.0) and ls.beats[3].downbeat
    assert ls.provenance.models["tala"] == "dadra@2"


def test_bad_tala_arguments(song, tmp_path):
    with pytest.raises(ValueError):
        run(song, tmp_path, TanpuraBackend(), tala="jhaptaal")
    with pytest.raises(ValueError):
        run(song, tmp_path, TanpuraBackend(), tala="dadra", beats_per_bar=3)
    with pytest.raises(ValueError):
        run(song, tmp_path, TanpuraBackend(), indian_mode="maybe")


class InstrumentalTanpura(TanpuraBackend):
    """No vocals: the melody (and Sa) come from Basic Pitch notes on the 'other' stem."""

    def separate(self, stereo, sr, device):
        stems = super().separate(stereo, sr, device)
        stems["vocals"] = np.zeros_like(stems["vocals"])
        return stems

    def transcribe(self, wav_path: Path):
        if wav_path.name.startswith("bass"):
            return super().transcribe(wav_path)
        # sarangi-like line on Sa = D: D E F# A, Sa held longest
        pattern = [(62, 1.0), (64, 0.5), (66, 0.5), (69, 0.8), (62, 1.2)]
        rows, t = [], 0.0
        while t < DUR - 1.5:
            for midi, d in pattern:
                rows.append([t, t + d - 0.05, midi, 0.6])
                t += d
        return {"notes": np.array(rows)}


def test_instrumental_indian_song_gets_sa_from_notes(song, tmp_path):
    ls = run(song, tmp_path, InstrumentalTanpura(), indian_mode="on").leadsheet
    assert ls.tonic is not None and ls.tonic.pc == 2
    assert ls.key.mode == "raga" and ls.drone
    assert all(n.ornament is None for n in ls.melody.notes)  # no f0: no gamak
