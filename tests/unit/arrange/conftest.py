from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from tartal.schema import LeadSheet

GOLDEN_LS = Path(__file__).parents[2] / "golden" / "golden.leadsheet.json"

CHORD_PCS = {
    "C:maj": (0, [0, 4, 7]),
    "G:maj": (7, [7, 11, 2]),
    "A:min": (9, [9, 0, 4]),
    "F:maj": (5, [5, 9, 0]),
}


def build_ls(
    melody: Sequence[tuple[int, int, int]] = (),
    bass: Sequence[tuple[int, int, int]] = (),
    chords: Sequence[tuple[int, int, str]] = (),
    *,
    bpm: float = 120.0,
    beats_per_bar: int = 4,
    n_bars: int = 2,
    beat_times: Sequence[float] | None = None,
) -> LeadSheet:
    """Synthetic lead sheet. melody/bass = (slot, dur_slots, midi); chords = (slot, dur, label)."""
    subdiv = 4
    n_beats = n_bars * beats_per_bar + 1
    period = 60.0 / bpm
    times = list(beat_times) if beat_times is not None else [i * period for i in range(n_beats)]

    def t(slot: float) -> float:
        b = slot / subdiv
        i = min(int(b), len(times) - 2)
        return times[i] + (b - i) * (times[i + 1] - times[i])

    d: dict[str, Any] = {
        "audio": {
            "sha256": "synthetic",
            "duration_s": t(n_bars * beats_per_bar * subdiv),
            "sr": 44100,
        },
        "provenance": {"created_at": "2026-12-12T00:00:00Z", "models": {}},
        "meter": {"beats_per_bar": beats_per_bar},
        "tempo_bpm": bpm,
        "beats": [
            {
                "i": i,
                "t": tt,
                "bar": i // beats_per_bar,
                "pos": i % beats_per_bar,
                "downbeat": i % beats_per_bar == 0,
            }
            for i, tt in enumerate(times)
        ],
        "grid": {"subdiv": subdiv, "n_slots": n_bars * beats_per_bar * subdiv},
        "melody": {
            "notes": [
                {
                    "id": i,
                    "onset": t(s),
                    "offset": t(s + dur),
                    "slot": s,
                    "dur_slots": dur,
                    "midi": m,
                    "conf": 0.9,
                }
                for i, (s, dur, m) in enumerate(melody)
            ]
        },
        "bass": [
            {"onset": t(s), "offset": t(s + dur), "slot": s, "midi": m, "conf": 0.8}
            for s, dur, m in bass
        ],
        "chords": [
            {
                "start": t(s),
                "end": t(s + dur),
                "slot": s,
                "dur_slots": dur,
                "label": lab,
                "root_pc": CHORD_PCS[lab][0],
                "quality": lab.split(":")[1],
                "bass_pc": CHORD_PCS[lab][0],
                "pcs": CHORD_PCS[lab][1],
                "confidence": 0.8,
            }
            for s, dur, lab in chords
        ],
        "sections": [
            {
                "id": f"P{b + 1}",
                "label": "A",
                "start_slot": b * beats_per_bar * subdiv,
                "end_slot": (b + 1) * beats_per_bar * subdiv,
            }
            for b in range(n_bars)
        ],
    }
    return LeadSheet.model_validate(d)


@pytest.fixture
def make_ls() -> Callable[..., LeadSheet]:
    return build_ls


@pytest.fixture(scope="session")
def golden_ls() -> LeadSheet:
    return LeadSheet.model_validate_json(GOLDEN_LS.read_text(encoding="utf-8"))


def song_ls() -> LeadSheet:
    """Small C-major tune with chords and bass, 4 bars."""
    melody = [
        (0, 4, 72),
        (4, 4, 74),
        (8, 4, 76),
        (12, 4, 72),
        (16, 2, 71),
        (18, 2, 72),
        (20, 4, 74),
        (24, 8, 67),
        (32, 4, 69),
        (36, 4, 72),
        (40, 8, 76),
        (48, 4, 77),
        (52, 4, 76),
        (56, 8, 72),
    ]
    bass = [(0, 8, 48), (16, 8, 43), (32, 8, 45), (48, 8, 41)]
    chords = [(0, 16, "C:maj"), (16, 16, "G:maj"), (32, 16, "A:min"), (48, 16, "F:maj")]
    return build_ls(melody, bass, chords, n_bars=4)


@pytest.fixture
def song() -> LeadSheet:
    return song_ls()
