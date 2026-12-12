"""Deterministic synthetic test audio: a melody over a chord pad, bass and clicks.

Not music anyone will enjoy; it gives every model something to find (pitch, beats, chords,
bass) without committing any audio. Pure numpy, no I/O.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

# I-V-vi-IV in D major, one chord per bar; MIDI notes.
_CHORDS = [(50, 54, 57), (45, 49, 52), (47, 50, 54), (43, 47, 50)]
_MELODY = [74, 76, 78, 76, 73, 74, 76, 73, 71, 73, 74, 71, 67, 69, 71, 74]


def _hz(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69) / 12)


def _tone(
    freq: float, n: int, sr: int, harmonics: int = 4, decay: float = 3.0
) -> npt.NDArray[np.float64]:
    t = np.arange(n) / sr
    wave = sum(np.sin(2 * np.pi * freq * k * t) / k for k in range(1, harmonics + 1))
    env = np.exp(-decay * t) * np.minimum(1.0, t / 0.01)
    return np.asarray(wave * env, dtype=np.float64)


def synthetic_song(
    duration_s: float = 30.0, sr: int = 44100, bpm: float = 96.0
) -> npt.NDArray[np.float32]:
    """Mono float32 in [-1, 1]. Same output for the same arguments."""
    n_total = int(duration_s * sr)
    out = np.zeros(n_total)
    beat = 60.0 / bpm
    n_beat = int(beat * sr)
    n_beats = int(duration_s / beat)
    for b in range(n_beats):
        start = b * n_beat
        n = min(n_beat, n_total - start)
        if n <= 0:
            break
        bar, pos = divmod(b, 4)
        chord = _CHORDS[bar % len(_CHORDS)]
        seg = np.zeros(n)
        # melody: one note per beat
        seg += 0.35 * _tone(_hz(_MELODY[b % len(_MELODY)]), n, sr, harmonics=3, decay=1.5)
        # pad: chord tones an octave up
        for m in chord:
            seg += 0.08 * _tone(_hz(m + 12), n, sr, harmonics=2, decay=0.5)
        # bass on beats 1 and 3
        if pos in (0, 2):
            seg += 0.3 * _tone(_hz(chord[0] - 12), n, sr, harmonics=3, decay=2.0)
        # click, accented on the downbeat
        nc = min(n, int(0.02 * sr))
        click = np.random.default_rng(b).standard_normal(nc) * np.exp(-np.arange(nc) / (0.003 * sr))
        seg[:nc] += (0.25 if pos == 0 else 0.12) * click
        out[start : start + n] += seg
    peak = float(np.max(np.abs(out))) or 1.0
    return (0.9 * out / peak).astype(np.float32)
