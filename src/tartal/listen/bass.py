"""Basic Pitch (ONNX, CPU) note events: the bass line, and the melody fallback on 'other'.

``transcribe`` needs the ``models`` extra and reads a WAV by path (the cached stem).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import numpy.typing as npt

from tartal.schema import BassNote

from .grid import time_to_slot
from .instrumental import fold_octaves
from .notes import RawNote

VERSION = "basic-pitch-0.4.0-onnx"
PROVENANCE = "basic-pitch@0.4.0"
BASS_RANGE = (28, 55)
_ONSET_TOL_S = 0.03
_LEGATO_S = 0.05  # overlap tolerated between consecutive melody notes
_ACCOMP_BELOW = 7  # semitones: lower than a fifth under a held note = accompaniment


def transcribe(wav_path: Path) -> dict[str, np.ndarray]:
    """(N, 4) array: onset s, offset s, MIDI, amplitude."""
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    _, _, events = predict(str(wav_path), ICASSP_2022_MODEL_PATH)
    rows = sorted((float(e[0]), float(e[1]), float(e[2]), float(e[3])) for e in events)
    return {"notes": np.array(rows, dtype=np.float64).reshape(-1, 4)}


def bass_line(
    events: npt.ArrayLike,
    beat_times: npt.ArrayLike,
    subdiv: int = 4,
    midi_range: tuple[int, int] = BASS_RANGE,
) -> list[BassNote]:
    """Lowest note per onset slot, inside the bass range."""
    ev = np.asarray(events, dtype=np.float64).reshape(-1, 4)
    ev = ev[(ev[:, 2] >= midi_range[0]) & (ev[:, 2] <= midi_range[1])]
    if len(ev) == 0:
        return []
    slots = time_to_slot(ev[:, 0], beat_times, subdiv)
    best: dict[int, np.ndarray] = {}
    for s, row in zip(slots.tolist(), ev, strict=True):
        if s >= 0 and (s not in best or row[2] < best[s][2]):
            best[s] = row
    return [
        BassNote(
            onset=round(r[0], 4),
            offset=round(max(r[1], r[0] + 1e-3), 4),
            slot=s,
            midi=int(r[2]),
            conf=float(np.clip(r[3], 0.0, 1.0)),
        )
        for s, r in sorted(best.items())
    ]


def top_line(
    events: npt.ArrayLike,
    start_s: float,
    end_s: float,
    min_dur_s: float = 0.06,
    *,
    floor: int | None = None,
    fold: bool = False,
) -> list[RawNote]:
    """Skyline melody from polyphonic notes with onsets in [start_s, end_s) (fallback melody).

    Notes under ``floor`` (``instrumental.register_floor``: the lower hand) are never melody.
    Highest note per onset; a note starting more than a fifth under a still-sounding melody
    note is accompaniment and skipped (legato steps down are kept); with ``fold``, octave
    slips are folded back to their line (``instrumental.fold_octaves``); notes still over an
    octave from both neighbours are dropped; the result is monophonic (each note ends where
    the next starts).
    """
    ev = np.asarray(events, dtype=np.float64).reshape(-1, 4)
    ev = ev[(ev[:, 0] >= start_s) & (ev[:, 0] < end_s)]
    if floor is not None:
        ev = ev[np.rint(ev[:, 2]) >= floor]
    ev = ev[np.lexsort((-ev[:, 2], ev[:, 0]))]
    groups: list[np.ndarray] = []
    for row in ev:
        if groups and row[0] - groups[-1][0] <= _ONSET_TOL_S:
            if row[2] > groups[-1][2]:
                groups[-1] = row
        else:
            groups.append(row)
    sky: list[np.ndarray] = []
    for r in groups:
        held = sky[-1] if sky else None
        if held is not None and r[0] < held[1] - _LEGATO_S and r[2] < held[2] - _ACCOMP_BELOW:
            continue  # well under a still-sounding melody note: accompaniment
        sky.append(r.copy())
    if fold:
        for r, m in zip(sky, fold_octaves([int(r[2]) for r in sky]), strict=True):
            r[2] = m
    keep = [
        r
        for k, r in enumerate(sky)
        if not (
            0 < k < len(sky) - 1
            and abs(r[2] - sky[k - 1][2]) > 12
            and abs(r[2] - sky[k + 1][2]) > 12
        )
    ]
    out: list[RawNote] = []
    for k, r in enumerate(keep):
        offset = min(r[1], keep[k + 1][0]) if k + 1 < len(keep) else r[1]
        if offset - r[0] >= min_dur_s:
            out.append(RawNote(r[0], offset, int(r[2]), 0.0, float(np.clip(r[3], 0.0, 1.0))))
    return out
