"""Indian-music metrics (stage 6): glides kept as one-string slides. Pure.

``glide_slides(tab, ls)``: of the lead sheet's glides (melody notes with a ``slide`` ornament whose
next note starts where it ends, on the target pitch: the glides a tab can play as a slide), how
many the tab plays as ``slide_to`` with both notes fretted on one string. Reported per level (only
levels whose ``ornaments`` keep slides can score > 0).
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

from tartal.schema import LeadSheet, TabIR, TabNote


@dataclass(frozen=True)
class GlideReport:
    glides: int  # playable glides in the lead sheet
    slides: int  # of those, written as one-string slides in the tab
    rate: float | None  # slides / glides (None without glides)


def playable_glides(ls: LeadSheet) -> list[int]:
    """Slots of melody notes whose slide goes legato into the next note, on its pitch."""
    notes = ls.melody.notes
    out = []
    for a, b in pairwise(notes):
        o = a.ornament
        legato = b.slot == a.slot + a.dur_slots
        if o is not None and o.type == "slide" and legato and b.midi == o.to_midi != a.midi:
            out.append(a.slot)
    return out


def _melody_by_slot(tab: TabIR) -> list[tuple[int, TabNote]]:
    return sorted(
        ((e.slot, n) for b in tab.bars for e in b.events for n in e.notes if n.role == "melody"),
        key=lambda x: x[0],
    )


def glide_slides(tab: TabIR, ls: LeadSheet) -> GlideReport:
    glides = playable_glides(ls)
    mel = _melody_by_slot(tab)
    index = {slot: k for k, (slot, _) in enumerate(mel)}
    slides = 0
    for slot in glides:
        k = index.get(slot)
        if k is None or k + 1 >= len(mel):
            continue
        a, b = mel[k][1], mel[k + 1][1]
        if a.technique == "slide_to" and a.string == b.string and a.fret > 0 and b.fret > 0:
            slides += 1
    return GlideReport(len(glides), slides, round(slides / len(glides), 4) if glides else None)
