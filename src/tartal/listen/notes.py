"""f0 track -> notes (generic, no ornaments), then notes -> slots. Pure numpy.

Segmentation: median-filter the pitch (in cents) inside each voiced run; start a new note when
the pitch moves more than ``jump_cents`` from the current note's median or voicing drops;
drop notes shorter than ``min_dur_s``; note pitch = median of the steady middle part,
``cents`` = residual from the nearest MIDI note. Indian mode segments with ``indian.gamak``
instead, which sets ``RawNote.ornament``; ``quantise_notes`` turns it into the lead sheet's
ornament (a slide's ``glide`` times become its ``dur_slots``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
from pydantic import TypeAdapter
from scipy.ndimage import median_filter

from tartal.schema import MelodyNote
from tartal.schema.leadsheet import Ornament

from .grid import time_to_slot

VERSION = "notes-1"


@dataclass(frozen=True)
class RawNote:
    onset: float
    offset: float
    midi: int
    cents: float
    conf: float
    ornament: dict[str, Any] | None = None  # set by indian.gamak (see quantise_notes)


_ORNAMENT: TypeAdapter[Any] = TypeAdapter(Ornament)


def _ornament(n: RawNote, beat_times: npt.ArrayLike, subdiv: int) -> Any:
    if n.ornament is None:
        return None
    o = dict(n.ornament)
    if o["type"] == "slide":
        t0, t1 = o.pop("glide", (n.offset, n.offset))
        a, b = time_to_slot(np.array([t0, t1]), beat_times, subdiv).tolist()
        o["dur_slots"] = max(1, int(b) - int(a))
    return _ORNAMENT.validate_python(o)


def _runs(mask: npt.NDArray[np.bool_]) -> list[tuple[int, int]]:
    edges = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1), strict=True))


def _split_run(c: np.ndarray, jump: float) -> list[tuple[int, int]]:
    segs, start = [], 0
    for i in range(1, len(c)):
        if abs(c[i] - np.median(c[start:i])) > jump:
            segs.append((start, i))
            start = i
    segs.append((start, len(c)))
    return segs


def _steady_median(c: np.ndarray) -> float:
    n = len(c)
    trim = n // 5 if n >= 5 else 0
    return float(np.median(c[trim : n - trim]))


def segment_notes(
    f0_hz: npt.ArrayLike,
    conf: npt.ArrayLike,
    hop_s: float = 0.01,
    *,
    jump_cents: float = 70.0,
    min_dur_s: float = 0.06,
    median_frames: int = 5,
) -> list[RawNote]:
    f0 = np.asarray(f0_hz, dtype=np.float64)
    cf = np.asarray(conf, dtype=np.float64)
    voiced = f0 > 0
    min_frames = round(min_dur_s / hop_s)
    out: list[tuple[int, int, int, float, float, int]] = []  # a, b, midi, cents, conf, run
    for run_id, (a, b) in enumerate(_runs(voiced)):
        c = 1200.0 * np.log2(f0[a:b] / 440.0) + 6900.0  # MIDI * 100
        if len(c) >= 3:
            c = median_filter(c, size=min(median_frames, len(c) | 1), mode="nearest")
        for sa, sb in _split_run(c, jump_cents):
            if sb - sa < min_frames:
                continue
            med = _steady_median(c[sa:sb])
            midi = int(np.rint(med / 100.0))
            prev = out[-1] if out else None
            if prev and prev[5] == run_id and prev[2] == midi and a + sa - prev[1] < min_frames:
                # same pitch either side of a dropped blip or a drift split: one note
                out[-1] = (prev[0], a + sb, midi, prev[3], prev[4], run_id)
                continue
            mean_conf = float(np.clip(cf[a + sa : a + sb].mean(), 0.0, 1.0))
            out.append((a + sa, a + sb, midi, med - 100.0 * midi, mean_conf, run_id))
    return [
        RawNote(onset=a * hop_s, offset=b * hop_s, midi=m, cents=round(ct, 1), conf=cn)
        for a, b, m, ct, cn, _ in out
    ]


def quantise_notes(
    notes: list[RawNote], beat_times: npt.ArrayLike, subdiv: int = 4
) -> list[MelodyNote]:
    """Snap to slots; drop notes before slot 0; one note per slot (the longer wins)."""
    if not notes:
        return []
    starts = time_to_slot(np.array([n.onset for n in notes]), beat_times, subdiv)
    ends = time_to_slot(np.array([n.offset for n in notes]), beat_times, subdiv)
    kept: list[tuple[int, int, RawNote]] = []
    for s, e, n in zip(starts.tolist(), ends.tolist(), notes, strict=True):
        if s < 0:
            continue
        if kept and kept[-1][0] == s:
            if (n.offset - n.onset) > (kept[-1][2].offset - kept[-1][2].onset):
                kept[-1] = (s, e, n)
            continue
        kept.append((s, e, n))
    out: list[MelodyNote] = []
    for k, (s, e, n) in enumerate(kept):
        dur = max(1, e - s)
        offset = n.offset
        if k + 1 < len(kept):
            dur = min(dur, kept[k + 1][0] - s)
            offset = min(offset, kept[k + 1][2].onset)
        out.append(
            MelodyNote(
                id=k,
                onset=round(n.onset, 4),
                offset=round(max(offset, n.onset + 1e-3), 4),
                slot=s,
                dur_slots=dur,
                midi=n.midi,
                cents=float(np.clip(n.cents, -50.0, 50.0)),
                conf=n.conf,
                ornament=_ornament(n, beat_times, subdiv),
            )
        )
    return out
