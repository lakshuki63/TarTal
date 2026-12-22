"""Hard playability rules. ``check`` returns the reasons an event fails (empty = playable)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from tartal.schema import HandProfile

from .fingering import Note, finger
from .geometry import event_span_mm, fret_span
from .levels import LevelConfig


def check(
    notes: Sequence[Note],
    capo: int,
    profile: HandProfile,
    level_cfg: LevelConfig,
    melody: Note | None = None,
) -> list[str]:
    """Check one event's ``(string, fret_rel)`` notes against the hand and the level.

    ``melody`` is the note carrying the melody, if any; it must be in ``notes`` and be the highest
    sounding pitch (unisons allowed).
    """
    reasons: list[str] = []
    for string, n in Counter(s for s, _ in notes).items():
        if n > 1:
            reasons.append(f"{n} notes on string {string}")

    fing = finger(notes, capo)
    span = event_span_mm(notes, capo, profile.scale_length_mm)
    if level_cfg.max_fret_span is not None:  # frets-not-mm baseline
        if fret_span(notes) > level_cfg.max_fret_span:
            reasons.append(f"span {fret_span(notes)} frets > max {level_cfg.max_fret_span}")
    elif span > profile.max_span_mm:
        reasons.append(f"span {span:.1f} mm > max {profile.max_span_mm:.1f} mm")
    if fing.fingers > level_cfg.max_fingers:
        reasons.append(f"{fing.fingers} fingers > max {level_cfg.max_fingers}")
    if fing.barre is not None:
        if level_cfg.barre == "none":
            reasons.append(f"barre at fret {fing.barre[0]} not allowed at this level")
        elif level_cfg.barre == "partial" and fing.barre_kind == "full":
            reasons.append(f"full barre at fret {fing.barre[0]} not allowed (partial only)")
    for string, fret in notes:
        if fret > level_cfg.max_fret:
            reasons.append(f"fret {fret} on string {string} > max {level_cfg.max_fret}")

    if melody is not None:
        if melody not in notes:
            reasons.append(f"melody note {melody} not in the event")
        else:
            if melody[0] not in level_cfg.melody_strings:
                reasons.append(
                    f"melody on string {melody[0]} not allowed at this level "
                    f"(strings {level_cfg.melody_strings})"
                )
            tuning = profile.tuning
            top = tuning[melody[0] - 1] + capo + melody[1]
            if any(tuning[s - 1] + capo + f > top for s, f in notes):
                reasons.append("melody is not the highest sounding pitch")
    return reasons
