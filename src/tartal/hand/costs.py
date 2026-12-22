"""Soft costs for one event: physical effort, hand movement and musical fit.

Weights come from the level config (``configs/levels.yaml``). ``c_phys`` and ``c_move`` are
returned unweighted at the top level: the arranger computes
``w.phys * c_phys + w.move * c_move + c_music (+ w.lm * c_lm)``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from tartal.schema import HandProfile

from .fingering import Note, finger
from .fitts import move_time
from .geometry import event_span_mm, fret_pos_mm, fret_span, fret_width_mm
from .levels import LevelConfig

MOVE_DISTANCE_COST_PER_MM = 0.01


def c_phys(notes: Sequence[Note], capo: int, profile: HandProfile, level_cfg: LevelConfig) -> float:
    """Effort of holding the shape: stretch², fingers, barre, neck position, minus open strings.

    The neck position counts from the capo (the player's first position), as in
    ``eval.difficulty``: a capo alone does not make the same shapes harder.
    """
    w = level_cfg.w
    fing = finger(notes, capo)
    if level_cfg.max_fret_span is not None:  # frets-not-mm baseline
        stretch = fret_span(notes) / level_cfg.max_fret_span
    else:
        stretch = event_span_mm(notes, capo, profile.scale_length_mm) / profile.max_span_mm
    open_used = sum(1 for _, f in notes if f == 0)
    return (
        w.stretch * stretch**2
        + w.fingers * fing.fingers / 4
        + w.barre * (fing.barre is not None)
        + w.pos * (fing.position - capo if fing.position else 0) / 12
        - w.open * open_used
    )


def c_move(
    prev: int | None,
    cur: Sequence[Note],
    dt_s: float,
    capo: int,
    profile: HandProfile,
) -> float:
    """Cost of moving the hand from abs fret ``prev`` to event ``cur`` within ``dt_s`` seconds.

    Cost = max(0, MT - dt) / dt + 0.01 * D(mm). Zero if the hand does not move, if ``cur`` uses only
    open strings (the hand stays put and can move during it), or if there is no previous position.
    Pass ``dt_s`` = time since the last fretted event, so open-string events count as free time.
    """
    if dt_s <= 0:
        raise ValueError(f"dt_s must be > 0, got {dt_s}")
    target = finger(cur, capo).position
    if prev is None or target is None or target == prev:
        return 0.0
    L = profile.scale_length_mm
    D = abs(fret_pos_mm(target, L) - fret_pos_mm(prev, L))
    mt = move_time(D, fret_width_mm(target, L), profile.fitts.a, profile.fitts.b)
    return max(0.0, mt - dt_s) / dt_s + MOVE_DISTANCE_COST_PER_MM * D


@dataclass(frozen=True)
class EventContext:
    """What the lead sheet asks for at one event (used by ``c_music``)."""

    tuning: tuple[int, ...]
    capo: int
    melody_midi: int | None = None
    chord_pcs: tuple[int, ...] = ()
    root_pc: int | None = None
    bass_midi: int | None = None


def c_music(notes: Sequence[Note], ctx: EventContext, level_cfg: LevelConfig) -> float:
    """Musical fit: melody present and on top, chord tones covered, right bass note."""
    w = level_cfg.w
    pitches = [ctx.tuning[s - 1] + ctx.capo + f for s, f in notes]
    cost = 0.0
    if ctx.melody_midi is not None:
        if ctx.melody_midi not in pitches:
            cost += w.melody
        elif max(pitches) > ctx.melody_midi:
            cost += 0.5 * w.melody
    if ctx.chord_pcs and pitches:
        chord = set(ctx.chord_pcs)
        harmony = [p for p in pitches if p != ctx.melody_midi]
        covered = chord & {p % 12 for p in pitches}
        outside = sum(1 for p in harmony if p % 12 not in chord)
        cost += w.chord * (1 - len(covered) / len(chord) + 0.5 * outside)
        target = ctx.bass_midi % 12 if ctx.bass_midi is not None else ctx.root_pc
        if target is not None and len(pitches) >= 2 and min(pitches) % 12 != target:
            cost += w.bass
    return cost
