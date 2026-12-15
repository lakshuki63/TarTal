"""Sa estimation, raga filter, drone regions and tala regrouping (stage 6)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from tartal.indian.config import indian_config, load_indian
from tartal.indian.drone import drone_ratio, drone_regions, in_drone
from tartal.indian.raga import allowed_pcs, pc_shares
from tartal.indian.tala import TALAS, bar_beats, bars_per_cycle, is_sam, regroup
from tartal.indian.tonic import cents_error, estimate_sa, hz_to_cents, sa_offset_cents
from tartal.schema import Beat, ChordSpan

# --- Sa -------------------------------------------------------------------------------------


def synthetic_song(sa_hz: float, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Melody in Bilawal around Sa (Sa and Pa held longest), pitch jitter, 10 ms hop."""
    rng = np.random.default_rng(seed)
    # (semitones above Sa, seconds)
    phrase = [
        (0, 1.2),
        (2, 0.4),
        (4, 0.5),
        (5, 0.3),
        (7, 0.9),
        (9, 0.4),
        (7, 0.5),
        (4, 0.4),
        (2, 0.4),
        (0, 1.0),
        (-1, 0.3),
        (0, 0.8),
        (12, 0.6),
        (11, 0.3),
        (7, 0.6),
    ]
    f0: list[float] = []
    for semis, dur in phrase * 3:
        n = int(dur / 0.01)
        f = sa_hz * 2 ** (semis / 12) * 2 ** (rng.normal(0, 8, n) / 1200)
        f0 += list(f) + [0.0] * 5
    hz = np.array(f0)
    return hz, np.where(hz > 0, 0.8, 0.0)


@pytest.mark.parametrize(
    "sa_hz", [146.83, 138.59 * 2 ** (15 / 1200), 185.0 * 2 ** (-30 / 1200), 123.47]
)
def test_sa_recovered_within_20_cents(sa_hz):
    hz, conf = synthetic_song(sa_hz)
    drone = np.zeros(12)
    pc = round(float(hz_to_cents([sa_hz])[0]) / 100) % 12
    drone[pc], drone[(pc + 7) % 12] = 1.0, 0.6
    tonic = estimate_sa(hz, conf, drone, [(36 + pc, 2.0), (43 + pc, 1.0)])
    assert tonic is not None
    assert abs(cents_error(tonic.hz, sa_hz)) <= 20
    assert tonic.pc == pc
    assert 110 <= tonic.hz < 220


def test_drone_breaks_a_sa_pa_tie():
    # melody that sits equally on two neighbouring notes: the drone decides which is Sa
    f = np.array([146.83] * 300 + [164.81] * 300)  # D3 and E3
    conf = np.full(len(f), 0.8)
    d_chroma = np.zeros(12)
    d_chroma[2], d_chroma[9] = 1.0, 0.5  # drone on D (Sa) and A (Pa)
    tonic = estimate_sa(f, conf, d_chroma)
    assert tonic is not None and tonic.pc == 2


def test_sa_none_without_voiced_frames():
    assert estimate_sa(np.zeros(100), np.zeros(100)) is None


def test_sa_offset_and_cents_error():
    assert cents_error(440.0, 220.0) == pytest.approx(0.0)
    assert cents_error(440.0 * 2 ** (30 / 1200), 110.0) == pytest.approx(30.0)
    from tartal.schema import Tonic

    t = Tonic(pc=2, hz=146.83 * 2 ** (-20 / 1200), confidence=1.0, method="x")
    assert sa_offset_cents(t) == pytest.approx(-20.0, abs=0.1)


# --- raga ------------------------------------------------------------------------------------


@dataclass
class N:
    midi: int
    onset: float
    offset: float


def test_allowed_pcs_drops_rare_notes_and_orders_from_sa():
    notes = [N(62, 0, 2.0), N(64, 2, 3.0), N(66, 3, 4.0), N(69, 4, 6.0), N(67, 6, 6.01)]
    # D major-ish around Sa = D; G (67) is under 2 % of the time
    assert allowed_pcs(notes, 2) == [2, 4, 6, 9]
    assert sum(pc_shares(notes)) == pytest.approx(1.0)
    assert allowed_pcs([], 0) == []


# --- drone -----------------------------------------------------------------------------------


def chord(slot: int, dur: int, label: str, conf: float) -> ChordSpan:
    pcs = {"N": [], "C:maj": [0, 4, 7], "G:maj": [7, 11, 2]}[label]
    root = None if label == "N" else pcs[0]
    return ChordSpan(
        start=slot * 0.125,
        end=(slot + dur) * 0.125,
        slot=slot,
        dur_slots=dur,
        label=label,
        root_pc=root,
        quality="" if label == "N" else "maj",
        bass_pc=root,
        pcs=pcs,
        confidence=conf,
    )


def test_drone_on_a_tanpura_track():
    # 16 bars of 4/4: no chords or low-confidence chords throughout
    chords = [chord(0, 64, "N", 0.2), chord(64, 64, "C:maj", 0.3), chord(128, 128, "N", 0.1)]
    regions = drone_regions(chords, 256, 16)
    assert drone_ratio(regions, 256) == pytest.approx(1.0)
    assert in_drone(regions, 100)


def test_no_drone_on_a_pop_track():
    chords = [
        chord(s, 16, "C:maj" if (s // 16) % 2 == 0 else "G:maj", 0.8) for s in range(0, 256, 16)
    ]
    assert drone_regions(chords, 256, 16) == []


def test_drone_only_where_the_chords_stop():
    pop = [chord(s, 16, "C:maj", 0.8) for s in range(0, 128, 16)]
    alap = [chord(128, 128, "N", 0.0)]
    regions = drone_regions(pop + alap, 256, 16)
    assert regions and regions[0].start_slot >= 64 and regions[-1].end_slot == 256
    assert not in_drone(regions, 10)
    assert 0.3 < drone_ratio(regions, 256) < 0.8


# --- tala ------------------------------------------------------------------------------------


def beats(n: int) -> list[Beat]:
    return [Beat(i=i, t=0.5 * i, bar=i // 4, pos=i % 4, downbeat=i % 4 == 0) for i in range(n)]


def test_talas_match_config():
    cfg = indian_config()
    assert {k: v.beats for k, v in cfg.talas.items()} == TALAS
    load_indian()  # vibhags add up


@pytest.mark.parametrize(
    ("tala", "bpb", "cycle"),
    [("teentaal", 4, 4), ("keherwa", 4, 2), ("dadra", 3, 2), ("rupak", 7, 1)],
)
def test_regroup_vibhag_bars(tala, bpb, cycle):
    out = regroup(beats(40), tala, sam_beat=2)
    assert bar_beats(tala) == bpb and bars_per_cycle(tala) == cycle
    assert out[0].t == 1.0 and out[0].downbeat and out[0].i == 0
    assert [b.pos for b in out[: bpb + 1]] == [*range(bpb), 0]
    assert all(b.bar == b.i // bpb for b in out)
    assert is_sam(0, 0, tala) and is_sam(cycle, 0, tala) == True  # noqa: E712
    assert not is_sam(0, 1, tala) and not is_sam(0, 0, None)


def test_regroup_rejects_bad_input():
    with pytest.raises(ValueError):
        regroup(beats(4), "jhaptaal")
    with pytest.raises(ValueError):
        regroup(beats(4), "dadra", sam_beat=9)


def test_drone_tone_needs_a_held_pitch_class():
    from tartal.indian.drone import has_drone_tone

    rng = np.random.default_rng(1)
    melody_only = np.zeros((200, 12))
    melody_only[np.arange(200), rng.integers(0, 12, 200)] = 1.0  # one moving note per frame
    assert not has_drone_tone(melody_only)
    tanpura = melody_only * 0.8
    tanpura[:, 2] = np.maximum(tanpura[:, 2], 0.9)  # Sa = D held throughout
    tanpura[:, 9] = np.maximum(tanpura[:, 9], 0.6)  # Pa
    assert has_drone_tone(tanpura)
