"""Tiny hand-built tabs and lead sheets for the metric tests.

Time base everywhere: 60 bpm, 4 slots per beat, start 0 s -> slot s plays at s * 0.25 s.
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from tartal.schema import (
    Bar,
    EventCost,
    HandProfile,
    LeadSheet,
    Shape,
    TabEvent,
    TabIR,
    TabNote,
    TabSummary,
)

TUNING = [64, 59, 55, 50, 45, 40]
SHA = "tiny"

# (slot, dur_slots, [(string, fret, role[, technique])])
EventSpec = tuple[int, int, Sequence[tuple]]


def build_tab(
    events: Sequence[EventSpec],
    *,
    capo: int = 0,
    level: int = 1,
    scale: float = 648.0,
    span: float = 100.0,
    difficulty: float = 0.0,
    bpb: int = 4,
    sha: str = SHA,
) -> TabIR:
    """A tab whose ``shape`` fields are deliberately empty: metrics must not trust them."""
    per_bar = bpb * 4
    n_bars = max((s // per_bar for s, _, _ in events), default=0) + 1
    bars = [Bar(index=i) for i in range(n_bars)]
    for slot, dur, notes in events:
        bars[slot // per_bar].events.append(
            TabEvent(
                slot=slot,
                dur_slots=dur,
                notes=[
                    TabNote(
                        string=n[0],
                        fret=n[1],
                        role=n[2],
                        midi=TUNING[n[0] - 1] + capo + n[1],
                        technique=n[3] if len(n) > 3 else None,
                    )
                    for n in notes
                ],
                shape=Shape(id="x", fingers=0, span_mm=0.0, position_fret=0),
                cost=EventCost(phys=0, music=0, move=0),
            )
        )
    return TabIR(
        leadsheet_sha=sha,
        profile=HandProfile(max_span_mm=span, scale_length_mm=scale),
        level=level,
        capo=capo,
        tuning=TUNING,
        tempo_bpm=60.0,
        start_s=0.0,
        time_sig=(bpb, 4),
        subdiv=4,
        bars=bars,
        summary=TabSummary(
            total_cost=0,
            max_span_mm=0,
            fast_moves=0,
            melody_coverage=0,
            chord_coverage=0,
            difficulty=difficulty,
        ),
    )


def build_ls(
    melody: Sequence[tuple] = (),
    chords: Sequence[tuple] = (),
    *,
    n_beats: int = 8,
    tonic_hz: float | None = None,
    sha: str = SHA,
) -> LeadSheet:
    """melody: (slot, dur_slots, midi[, ornament dict]); chords: (slot, dur_slots, label,
    root_pc, quality, confidence)."""
    notes = []
    for i, m in enumerate(melody):
        slot, dur, midi = m[:3]
        notes.append(
            {
                "id": i,
                "onset": slot * 0.25,
                "offset": (slot + dur) * 0.25,
                "slot": slot,
                "dur_slots": dur,
                "midi": midi,
                "conf": 0.9,
                "ornament": m[3] if len(m) > 3 else None,
            }
        )
    chord_spans = [
        {
            "start": slot * 0.25,
            "end": (slot + dur) * 0.25,
            "slot": slot,
            "dur_slots": dur,
            "label": label,
            "root_pc": root,
            "quality": quality,
            "bass_pc": root,
            "pcs": [],
            "confidence": conf,
        }
        for slot, dur, label, root, quality, conf in chords
    ]
    data = {
        "audio": {"sha256": sha, "duration_s": n_beats, "sr": 44100},
        "provenance": {"created_at": "2026-12-21T00:00:00Z"},
        "meter": {"beats_per_bar": 4},
        "tempo_bpm": 60.0,
        "beats": [
            {"i": i, "t": float(i), "bar": i // 4, "pos": i % 4, "downbeat": i % 4 == 0}
            for i in range(n_beats)
        ],
        "grid": {"subdiv": 4, "n_slots": n_beats * 4},
        "melody": {"notes": notes},
        "chords": chord_spans,
    }
    if tonic_hz is not None:
        data["tonic"] = {"pc": 9, "hz": tonic_hz, "confidence": 0.9, "method": "test"}
    return LeadSheet.model_validate(data)


@pytest.fixture
def tab_of():
    return build_tab


@pytest.fixture
def ls_of():
    return build_ls
