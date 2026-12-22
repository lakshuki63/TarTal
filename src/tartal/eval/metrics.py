"""The six evaluation metrics (stage 7a). Pure: Tab IR (+ lead sheet) in, numbers out.

They read only the tab's notes and timing (``eval.notes``), never its ``shape``/``cost``/
``summary`` fields, so they score any Tab IR the same way, including baselines that did not use
the hand model. ``nan`` means "not defined for this input" (e.g. no chord-bearing beat).

1. ``melody_accuracy``: top voice vs the lead-sheet melody, ``mir_eval`` raw pitch and raw chroma
   accuracy (octave-tolerant) on a 10 ms grid, against the lead sheet's quantised MIDI notes
   (notes as written, so shortened notes count as silence); plus ``melody_note_accuracy``, the
   same per note onset, independent of written length.
2. ``chord_coverage``: share of chord-bearing beats (label != N, confidence >= 0.45) where the
   notes sounding at the beat contain the chord's root and third (root only if it has no third).
3. ``reach_rate``: share of shapes (events with >= 2 fretted notes) whose span in mm, recomputed on
   absolute frets for the tab's scale length, is <= each player span.
4. ``stretch_and_moves``: max span (mm), hand moves and fast moves (Fitts move time > time since
   the last fretted event). Hand = a 4-fret frame, as in the arranger (``arranger.frame_move``).
5. ``monotonicity``: share of adjacent level pairs where difficulty strictly rises (difficulty
   from ``eval.difficulty`` on shapes recomputed from the notes).
6. ``indian_checks``: Sa error (cents, octave-folded) against an annotation, and the share of
   playable glides written as one-string slides (``eval.indian.glide_slides``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from itertools import pairwise

import mir_eval
import numpy as np

from tartal.hand.fingering import MAX_FINGERS, finger
from tartal.hand.fitts import move_time
from tartal.hand.geometry import event_span_mm, fret_pos_mm, fret_width_mm
from tartal.schema import LeadSheet, Shape, TabIR

from .difficulty import DifficultyWeights, difficulty
from .indian import glide_slides
from .notes import tab_notes, top_voice

NAN = math.nan
HOP_S = 0.01  # melody grid (s)
CHORD_MIN_CONF = 0.45
EVAL_SPANS = (80.0, 100.0, 120.0)  # 01-interfaces §2: small / average / large hand
HAND_FRAME_FRETS = 4  # same frame as arrange.arranger.HAND_FRAME_FRETS

# Third above the root (semitones) per Harte quality; None = the chord has no third.
_THIRD: dict[str, int | None] = {
    "maj": 4, "min": 3, "dim": 3, "aug": 4, "maj6": 4, "min6": 3, "7": 4, "maj7": 4,
    "min7": 3, "minmaj7": 3, "dim7": 3, "hdim7": 3, "9": 4, "maj9": 4, "min9": 3, "11": 4,
    "min11": 3, "13": 4, "maj13": 4, "min13": 3,
    "sus2": None, "sus4": None, "sus4(b7)": None, "5": None, "1": None,
}  # fmt: skip


def chord_third(quality: str) -> int | None:
    """Semitones from root to third (None for sus/power chords); unknown qualities as listen does
    (``min...``/``m...`` minor, otherwise major)."""
    if quality in _THIRD:
        return _THIRD[quality]
    if quality.startswith("sus"):
        return None
    return 3 if quality.startswith(("min", "m", "dim", "hdim")) else 4


# --- 1. melody accuracy -----------------------------------------------------------------------


def _paint(n_frames: int, notes: Iterable[tuple[float, float, int]]) -> np.ndarray:
    """Frame-wise MIDI (0 = silent); overlapping notes keep the highest."""
    midi = np.zeros(n_frames)
    for on, off, m in notes:
        a, b = round(on / HOP_S), round(off / HOP_S)
        midi[a:b] = np.maximum(midi[a:b], m)
    return midi


def melody_accuracy(tab: TabIR, ls: LeadSheet) -> dict[str, float]:
    """``{raw_pitch, raw_chroma}`` of the tab's top voice against the lead-sheet melody."""
    ref = [(n.onset, n.offset, n.midi) for n in ls.melody.notes]
    if not ref:
        return {"raw_pitch": NAN, "raw_chroma": NAN}
    est = [(n.onset, n.offset, n.midi) for n in top_voice(tab)]
    end = max(off for _, off, _ in ref + est)
    n_frames = round(end / HOP_S) + 1
    ref_m, est_m = _paint(n_frames, ref), _paint(n_frames, est)
    ref_v, est_v = (ref_m > 0).astype(float), (est_m > 0).astype(float)
    # cents relative to 10 Hz (mir_eval's convention); 0 where silent
    ref_c = np.where(ref_m > 0, (ref_m - 69) * 100 + 1200 * np.log2(440 / 10), 0.0)
    est_c = np.where(est_m > 0, (est_m - 69) * 100 + 1200 * np.log2(440 / 10), 0.0)
    rpa = mir_eval.melody.raw_pitch_accuracy(ref_v, ref_c, est_v, est_c)
    rca = mir_eval.melody.raw_chroma_accuracy(ref_v, ref_c, est_v, est_c)
    return {"raw_pitch": round(float(rpa), 4), "raw_chroma": round(float(rca), 4)}


def melody_note_accuracy(tab: TabIR, ls: LeadSheet) -> dict[str, float]:
    """``{note_pitch, note_chroma}``: share of lead-sheet melody notes whose onset slot the tab's
    top voice plays with the same pitch / pitch class (a note not played counts as wrong).

    Unlike the frame metrics it ignores how long a note is written: the Tab IR has one rhythm per
    event, so a bass or fill event cuts the melody note in the tab, while the string still rings.
    """
    notes = ls.melody.notes
    if not notes:
        return {"note_pitch": NAN, "note_chroma": NAN}
    top = {n.slot: n.midi for n in top_voice(tab)}
    exact = sum(top.get(n.slot) == n.midi for n in notes)
    pc = sum(n.slot in top and top[n.slot] % 12 == n.midi % 12 for n in notes)
    return {"note_pitch": round(exact / len(notes), 4), "note_chroma": round(pc / len(notes), 4)}


# --- 2. chord coverage ------------------------------------------------------------------------


def chord_coverage(tab: TabIR, ls: LeadSheet) -> float:
    """Share of chord-bearing beats whose sounding notes contain root and third (nan if none).

    Beat ``i`` of the lead sheet sits on slot ``i * grid.subdiv``; a note sounds at that slot if
    its event starts at or before it and has not ended (``slot <= s < slot + dur_slots``).
    """
    step = ls.grid.subdiv
    beat_slots = [i * step for i in range(len(ls.beats))]
    sounding: dict[int, set[int]] = {s: set() for s in beat_slots}
    for n in tab_notes(tab):
        first = -(-n.slot // step) * step  # first beat slot >= n.slot
        for s in range(first, n.end_slot, step):
            if s in sounding:
                sounding[s].add(n.midi % 12)
    hits = total = 0
    for s in beat_slots:
        chord = next((c for c in ls.chords if c.slot <= s < c.slot + c.dur_slots), None)
        if chord is None or chord.label == "N" or chord.root_pc is None:
            continue
        if chord.confidence < CHORD_MIN_CONF:
            continue
        need = {chord.root_pc}
        third = chord_third(chord.quality)
        if third is not None:
            need.add((chord.root_pc + third) % 12)
        total += 1
        hits += need <= sounding[s]
    return round(hits / total, 4) if total else NAN


# --- 3. reach rate ----------------------------------------------------------------------------


def _shape_spans(tab: TabIR) -> list[float]:
    """Span (mm, absolute frets) of every event with >= 2 fretted notes."""
    L = tab.profile.scale_length_mm
    out = []
    for bar in tab.bars:
        for ev in bar.events:
            notes = [(n.string, n.fret) for n in ev.notes]
            if sum(f > 0 for _, f in notes) >= 2:
                out.append(event_span_mm(notes, tab.capo, L))
    return out


def reach_rate(tab: TabIR, spans: Iterable[float] = EVAL_SPANS) -> dict[float, float]:
    """``{span_mm: share of shapes within that span}`` (1.0 when the tab has no shapes)."""
    shape_spans = _shape_spans(tab)
    out = {}
    for s in spans:
        ok = sum(x <= s + 1e-9 for x in shape_spans)
        out[float(s)] = round(ok / len(shape_spans), 4) if shape_spans else 1.0
    return out


# --- 4. stretch and moves ---------------------------------------------------------------------


def stretch_and_moves(tab: TabIR) -> dict[str, float | int]:
    """``{max_span_mm, moves, fast_moves}``.

    The hand is a 4-fret frame placed by the first fretted event; an event that does not fit
    moves it (down to the new lowest fret, or up just enough for the highest one). A move is fast
    when the Fitts time (tab profile's a, b; target width = the new frame fret) exceeds the time
    since the previous fretted event: open strings in between give the hand time.
    """
    L = tab.profile.scale_length_mm
    a, b = tab.profile.fitts.a, tab.profile.fitts.b
    frame: int | None = None
    last_t = 0.0
    moves = fast = 0
    by_event: dict[int, list[int]] = {}
    times: dict[int, float] = {}
    for n in tab_notes(tab):
        times.setdefault(n.event, n.onset)
        if n.fret > 0:
            by_event.setdefault(n.event, []).append(tab.capo + n.fret)
    for k in sorted(by_event):
        lo, hi, t = min(by_event[k]), max(by_event[k]), times[k]
        if frame is None:
            frame = lo
        elif not (lo >= frame and hi <= frame + HAND_FRAME_FRETS - 1):
            new = lo if lo < frame else min(lo, hi - (HAND_FRAME_FRETS - 1))
            D = abs(fret_pos_mm(new, L) - fret_pos_mm(frame, L))
            moves += 1
            fast += move_time(D, fret_width_mm(new, L), a, b) > max(t - last_t, 1e-3)
            frame = new
        last_t = t
    return {
        "max_span_mm": round(max(_shape_spans(tab), default=0.0), 2),
        "moves": moves,
        "fast_moves": int(fast),
    }


# --- 5. monotonicity --------------------------------------------------------------------------


def with_recomputed_shapes(tab: TabIR) -> TabIR:
    """A copy whose ``shape`` fields and ``summary.{max_span_mm, fast_moves}`` come from the notes
    (``hand.fingering``, ``hand.geometry``, ``stretch_and_moves``), whatever system wrote it."""
    L = tab.profile.scale_length_mm
    out = tab.model_copy(deep=True)
    for bar in out.bars:
        for ev in bar.events:
            notes = [(n.string, n.fret) for n in ev.notes]
            fg = finger(notes, tab.capo)
            ev.shape = Shape(
                id=ev.shape.id,
                barre=None if fg.barre is None else fg.barre[0] - tab.capo,
                fingers=min(fg.fingers, MAX_FINGERS),
                span_mm=round(event_span_mm(notes, tab.capo, L), 2),
                position_fret=0 if fg.position is None else fg.position - tab.capo,
            )
    sm = stretch_and_moves(tab)
    out.summary.max_span_mm = float(sm["max_span_mm"])
    out.summary.fast_moves = int(sm["fast_moves"])
    return out


def difficulty_from_notes(tab: TabIR, weights: DifficultyWeights | None = None) -> float:
    """``eval.difficulty`` on the tab with shapes recomputed from its notes."""
    return round(difficulty(with_recomputed_shapes(tab), weights), 4)


def monotonicity(
    tabs_by_level: Mapping[int, TabIR],
    score: Callable[[TabIR], float] = difficulty_from_notes,
) -> float:
    """Share of adjacent level pairs (in level order) where the score strictly rises; ties do not
    count as a rise. nan with fewer than two levels."""
    levels = sorted(tabs_by_level)
    if len(levels) < 2:
        return NAN
    scores = [score(tabs_by_level[lv]) for lv in levels]
    rises = sum(b > a + 1e-9 for a, b in pairwise(scores))
    return round(rises / (len(levels) - 1), 4)


# --- 6. Indian checks -------------------------------------------------------------------------


def sa_error_cents(est_hz: float, annot_hz: float) -> float:
    """|est - annot| in cents, folded into one octave (0..600)."""
    c = 1200.0 * math.log2(est_hz / annot_hz)
    return abs((c + 600.0) % 1200.0 - 600.0)


def indian_checks(
    tab: TabIR, ls: LeadSheet, sa_annot_hz: float | None = None
) -> dict[str, float | int]:
    """``{sa_err_cents, glides, glide_slide_rate}``; nan where not defined."""
    sa = NAN
    if sa_annot_hz is not None and ls.tonic is not None:
        sa = round(sa_error_cents(ls.tonic.hz, sa_annot_hz), 1)
    g = glide_slides(tab, ls)
    return {
        "sa_err_cents": sa,
        "glides": g.glides,
        "glide_slide_rate": NAN if g.rate is None else g.rate,
    }
