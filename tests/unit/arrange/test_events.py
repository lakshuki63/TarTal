from __future__ import annotations

import pytest

from tartal.arrange.events import build_events


def test_merges_melody_bass_and_chord_onsets(make_ls) -> None:
    ls = make_ls(
        melody=[(0, 4, 72), (6, 2, 74)],
        bass=[(0, 8, 48), (8, 8, 43)],
        chords=[(0, 8, "C:maj"), (8, 8, "G:maj"), (12, 4, "C:maj")],
    )
    evs = build_events(ls)
    assert [e.slot for e in evs] == [0, 6, 8, 12]
    e0, e6, e8, e12 = evs
    assert (e0.melody_midi, e0.bass_midi, e0.root_pc) == (72, 48, 0)
    assert e0.chord_pcs == (0, 4, 7)
    assert e0.dur_slots == 4  # the melody note (4) sets it: the longer bass must not fill the pause
    assert (e6.melody_midi, e6.bass_midi, e6.root_pc) == (74, None, 0)
    assert e6.beat_pos is None and e0.beat_pos == 0 and e8.beat_pos == 2
    assert (e8.bass_midi, e8.root_pc, e8.melody_midi) == (43, 7, None)
    assert e12.bass_midi is None and e12.bass_target_pc == 0  # chord-only event


def test_no_chord_label_n_is_ignored(make_ls) -> None:
    ls = make_ls(melody=[(4, 4, 72)])
    ls = ls.model_copy(update={"chords": []})
    evs = build_events(ls)
    assert len(evs) == 1 and evs[0].chord_pcs == () and evs[0].bass_target_pc is None


def test_dt_follows_tempo_drift(make_ls) -> None:
    # beats speed up: 0.6 s, 0.5 s, 0.4 s ...
    times = [0.0, 0.6, 1.1, 1.5, 1.8, 2.1, 2.4, 2.7, 3.0]
    ls = make_ls(melody=[(0, 4, 72), (4, 4, 74), (8, 4, 76), (12, 4, 77)], beat_times=times)
    evs = build_events(ls)
    assert [e.t_s for e in evs] == pytest.approx([0.0, 0.6, 1.1, 1.5])
    assert [e.dt_s for e in evs[:3]] == pytest.approx([0.6, 0.5, 0.4])
    assert evs[-1].dt_s == pytest.approx(0.3)  # last event: its own length


def test_bar_and_section(make_ls) -> None:
    ls = make_ls(melody=[(2, 2, 72), (17, 2, 74)], n_bars=2)
    a, b = build_events(ls)
    assert (a.bar, a.section, b.bar, b.section) == (0, "P1", 1, "P2")


def test_golden_events_are_sorted_and_positive(golden_ls) -> None:
    evs = build_events(golden_ls)
    slots = [e.slot for e in evs]
    assert slots == sorted(set(slots))
    assert all(e.dur_slots >= 1 and e.dt_s > 0 for e in evs)
    assert sum(e.melody_midi is not None for e in evs) == len(golden_ls.melody.notes)


def test_slots_to_times_matches_slot_to_time() -> None:
    from tartal.arrange.events import slots_to_times
    from tartal.listen.grid import slot_to_time

    beats = [0.5, 1.0, 1.6, 2.1, 2.5]
    slots = [-3, 0, 1, 5, 7, 16, 17, 30]
    assert slots_to_times(slots, beats, 4) == pytest.approx(
        [slot_to_time(s, beats, 4) for s in slots]
    )
