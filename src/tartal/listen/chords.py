"""Chords: recogniser spans -> merged, parsed, scored and slotted ``ChordSpan``s.

``recognise`` needs the ``models`` extra and feeds soundfile-loaded audio to the package
internals (its own loader needs ffmpeg). Everything else is pure.

Confidence (the recogniser gives none) = 0.6 x cosine(mean chroma of the harmonic stems,
chord template) + 0.4 x stability (1 if the span lasts >= 1 beat, linearly less if shorter).
"""

from __future__ import annotations

import re
from typing import NamedTuple

import numpy as np
import numpy.typing as npt

from tartal.schema import ChordSpan

from .gpu import resolve_device
from .grid import time_to_slot

SR = 22050
VERSION = "chord_recognition-00825ad-normal"
PROVENANCE = "chord_recognition@00825ad"
CHROMA_VERSION = "chroma_cqt-hop1024"
CHROMA_HOP = 1024

_NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_LABEL = re.compile(r"^([A-G])([b#]*)(?::([^/]*))?(?:/(.+))?$")
QUALITIES: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "sus4(b7)": (0, 5, 7, 10),
    "maj6": (0, 4, 7, 9),
    "min6": (0, 3, 7, 9),
    "7": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11),
    "min7": (0, 3, 7, 10),
    "minmaj7": (0, 3, 7, 11),
    "dim7": (0, 3, 6, 9),
    "hdim7": (0, 3, 6, 10),
    "9": (0, 4, 7, 10, 2),
    "maj9": (0, 4, 7, 11, 2),
    "min9": (0, 3, 7, 10, 2),
    "11": (0, 4, 7, 10, 2, 5),
    "min11": (0, 3, 7, 10, 2, 5),
    "13": (0, 4, 7, 10, 2, 9),
    "maj13": (0, 4, 7, 11, 2, 9),
    "min13": (0, 3, 7, 10, 2, 9),
}
_DEGREE = {"1": 0, "b2": 1, "2": 2, "#2": 3, "b3": 3, "3": 4, "4": 5, "#4": 6, "b5": 6}
_DEGREE |= {"5": 7, "#5": 8, "b6": 8, "6": 9, "bb7": 9, "b7": 10, "7": 11, "9": 2, "b9": 1}


class RawChord(NamedTuple):
    start: float
    end: float
    label: str


def recognise(mono_22k: np.ndarray, device: str = "auto") -> list[list[float | str]]:
    from chord_recognition import Vocabulary, _vocab_path
    from chord_recognition.decoder import build_vocabulary, decode_chords
    from chord_recognition.features import HOP_LENGTH, compute_cqt
    from chord_recognition.model import load_ensemble, run_ensemble

    dev = resolve_device(device)
    cqt = compute_cqt(mono_22k.astype(np.float32))
    models = load_ensemble(device=dev)
    probs = run_ensemble(models, cqt, device=dev)
    del models
    vocab = build_vocabulary(_vocab_path(Vocabulary.NORMAL))
    spans = decode_chords(vocab, probs, hop_length=HOP_LENGTH, sr=SR)
    return [[float(s.start), float(s.end), str(s.chord)] for s in spans]


def chroma_track(mono_22k: np.ndarray) -> dict[str, np.ndarray]:
    import librosa

    chroma = librosa.feature.chroma_cqt(y=mono_22k.astype(np.float32), sr=SR, hop_length=CHROMA_HOP)
    t = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=SR, hop_length=CHROMA_HOP)
    return {"chroma": chroma.T.astype(np.float32), "t": t.astype(np.float64)}


def parse_label(label: str) -> tuple[int | None, str, int | None, list[int]]:
    """Harte label -> (root_pc, quality, bass_pc, pcs from the root). 'N'/'X' = no chord."""
    m = _LABEL.match(label.strip())
    if m is None:
        return None, "N", None, []
    letter, acc, quality, bass = m.groups()
    root = (_NOTE[letter] + acc.count("#") - acc.count("b")) % 12
    quality = quality or "maj"
    if quality in QUALITIES:
        intervals = QUALITIES[quality]
    else:
        intervals = QUALITIES["min"] if quality.startswith(("min", "m")) else QUALITIES["maj"]
    pcs = [(root + i) % 12 for i in intervals]
    bass_pc = root
    if bass:
        bass_pc = (root + _DEGREE.get(bass, 0)) % 12
        if bass_pc not in pcs:
            pcs.append(bass_pc)
    return root, quality, bass_pc, pcs


def merge_short_spans(spans: list[RawChord], min_dur: float) -> list[RawChord]:
    """Absorb spans shorter than ``min_dur`` into the longer neighbour; join equal neighbours."""
    out = _coalesce(sorted(spans))
    while len(out) > 1:
        durs = [s.end - s.start for s in out]
        k = int(np.argmin(durs))
        if durs[k] >= min_dur:
            break
        if k == 0:
            j = 1
        elif k == len(out) - 1:
            j = k - 1
        else:
            j = k - 1 if durs[k - 1] >= durs[k + 1] else k + 1
        a, b = min(j, k), max(j, k)
        keep = out[j]
        out[a : b + 1] = [RawChord(out[a].start, out[b].end, keep.label)]
        out = _coalesce(out)
    return out


def _coalesce(spans: list[RawChord]) -> list[RawChord]:
    out: list[RawChord] = []
    for s in spans:
        if out and out[-1].label == s.label:
            out[-1] = RawChord(out[-1].start, s.end, s.label)
        else:
            out.append(s)
    return out


def chord_confidence(chroma: npt.ArrayLike, pcs: list[int], dur_beats: float) -> float:
    c = np.asarray(chroma, dtype=np.float64)
    if pcs:
        tmpl = np.zeros(12)
        tmpl[pcs] = 1.0
        norm = float(np.linalg.norm(c) * np.linalg.norm(tmpl))
        cos = float(c @ tmpl / norm) if norm > 0 else 0.0
    else:
        cos = 0.5  # "no chord": no template to compare with
    stability = float(np.clip(dur_beats, 0.0, 1.0))
    return round(float(np.clip(0.6 * cos + 0.4 * stability, 0.0, 1.0)), 3)


def quantise_chords(
    spans: list[RawChord],
    beat_times: npt.ArrayLike,
    chroma: npt.ArrayLike,
    chroma_t: npt.ArrayLike,
    subdiv: int = 4,
) -> list[ChordSpan]:
    b = np.asarray(beat_times, dtype=np.float64)
    period = float(np.median(np.diff(b)))
    merged = merge_short_spans(spans, min_dur=0.5 * period)
    ch = np.asarray(chroma, dtype=np.float64)
    ct = np.asarray(chroma_t, dtype=np.float64)
    out: list[ChordSpan] = []
    prev_end = 0
    for s in merged:
        start_slot = max(time_to_slot(s.start, b, subdiv), prev_end)
        end_slot = time_to_slot(s.end, b, subdiv)
        if end_slot <= start_slot:
            continue
        sel = (ct >= s.start) & (ct < s.end)
        mean = ch[sel].mean(axis=0) if sel.any() else np.zeros(12)
        root, quality, bass_pc, pcs = parse_label(s.label)
        out.append(
            ChordSpan(
                start=round(s.start, 4),
                end=round(s.end, 4),
                slot=start_slot,
                dur_slots=end_slot - start_slot,
                label="N" if root is None else s.label,
                root_pc=root,
                quality=quality,
                bass_pc=bass_pc,
                pcs=pcs,
                confidence=chord_confidence(mean, pcs, (end_slot - start_slot) / subdiv),
            )
        )
        prev_end = end_slot
    return out
