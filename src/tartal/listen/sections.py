"""Fixed 8-bar phrases P1..Pn, labelled A/B/C by chord-sequence similarity."""

from __future__ import annotations

from collections.abc import Sequence
from string import ascii_uppercase

from tartal.schema import ChordSpan, Section

VERSION = "phrases8-1"
BARS_PER_PHRASE = 8
MAX_EDIT_DISTANCE = 2


def phrase_sections(
    n_slots: int, slots_per_bar: int, bars: int = BARS_PER_PHRASE
) -> list[tuple[int, int]]:
    step = slots_per_bar * bars
    return [(s, min(s + step, n_slots)) for s in range(0, n_slots, step)]


def levenshtein(a: Sequence[str], b: Sequence[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def _label(k: int) -> str:
    out = ""
    k += 1
    while k:
        k, r = divmod(k - 1, 26)
        out = ascii_uppercase[r] + out
    return out


def label_sections(seqs: Sequence[Sequence[str]], max_dist: int = MAX_EDIT_DISTANCE) -> list[str]:
    reps: list[tuple[str, Sequence[str]]] = []
    labels = []
    for seq in seqs:
        match = next((lab for lab, rep in reps if levenshtein(seq, rep) <= max_dist), None)
        if match is None:
            match = _label(len(reps))
            reps.append((match, seq))
        labels.append(match)
    return labels


def bar_chords(chords: list[ChordSpan], start: int, end: int, slots_per_bar: int) -> list[str]:
    """Chord label sounding at each bar line in [start, end)."""
    out = []
    for bar_slot in range(start, end, slots_per_bar):
        label = next((c.label for c in chords if c.slot <= bar_slot < c.slot + c.dur_slots), "N")
        out.append(label)
    return out


def build_sections(chords: list[ChordSpan], n_slots: int, slots_per_bar: int) -> list[Section]:
    spans = phrase_sections(n_slots, slots_per_bar)
    labels = label_sections([bar_chords(chords, a, b, slots_per_bar) for a, b in spans])
    return [
        Section(id=f"P{k + 1}", label=lab, start_slot=a, end_slot=b)
        for k, ((a, b), lab) in enumerate(zip(spans, labels, strict=True))
    ]
