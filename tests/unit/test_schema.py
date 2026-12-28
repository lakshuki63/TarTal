"""Contract tests for tartal.schema: round trips and rejected values."""

from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from tartal.schema import (
    STANDARD_TUNING,
    ArrangeOptions,
    ArrangeRequest,
    ChatReply,
    ChatRequest,
    ErrorResponse,
    HandProfile,
    Health,
    JobCreated,
    JobStatus,
    LeadSheet,
    TabIR,
    TabNote,
)


@pytest.mark.parametrize(
    ("model", "fixture"),
    [
        (LeadSheet, "leadsheet.example.json"),
        (HandProfile, "profile.example.json"),
        (ArrangeRequest, "arrange_request.example.json"),
        (TabIR, "tab.example.json"),
        (JobCreated, "job_created.example.json"),
        (JobStatus, "job_status.example.json"),
        (ErrorResponse, "error.example.json"),
        (Health, "health.example.json"),
        (ChatRequest, "chat_request.example.json"),
        (ChatReply, "chat_reply.example.json"),
    ],
)
def test_round_trip(model, fixture, load_fixture):
    data = load_fixture(fixture)
    obj = model.model_validate(data)
    assert obj.model_dump(mode="json") == data
    # JSON string round trip is stable too.
    again = model.model_validate_json(obj.model_dump_json())
    assert again == obj


def test_profile_defaults():
    p = HandProfile()
    assert p.max_span_mm == 100.0
    assert p.scale_length_mm == 648.0
    assert p.level == 1
    assert p.tuning == list(STANDARD_TUNING) == [64, 59, 55, 50, 45, 40]
    assert (p.fitts.a, p.fitts.b) == (0.10, 0.12)


def test_arrange_options_defaults():
    o = ArrangeOptions()
    assert o.capo == "auto" and o.texture == "auto" and o.k_best == 20 and o.seed == 0


@pytest.mark.parametrize("capo", [-1, 8, "max"])
def test_arrange_options_bad_capo(capo):
    with pytest.raises(ValidationError):
        ArrangeOptions(capo=capo)


@pytest.mark.parametrize("level", [0, 6])
def test_profile_bad_level(level):
    with pytest.raises(ValidationError):
        HandProfile(level=level)


def test_profile_bad_tuning_length():
    with pytest.raises(ValidationError):
        HandProfile(tuning=[64, 59, 55, 50, 45])


def test_unknown_key_rejected(load_fixture):
    data = load_fixture("profile.example.json")
    data["span"] = 90
    with pytest.raises(ValidationError):
        HandProfile.model_validate(data)


def _tab_note(data):
    return data["bars"][0]["events"][0]["notes"][0]


@pytest.mark.parametrize(
    ("field", "value"),
    [("string", 0), ("string", 7), ("fret", 25), ("fret", -1), ("technique", "tap")],
)
def test_tab_note_bad_values(load_fixture, field, value):
    data = load_fixture("tab.example.json")
    _tab_note(data)[field] = value
    with pytest.raises(ValidationError):
        TabIR.model_validate(data)


def test_tab_bend_technique_ok(load_fixture):
    data = load_fixture("tab.example.json")
    note = _tab_note(data)
    note["technique"] = "bend:100"
    TabIR.model_validate(data)


def test_tab_midi_must_match_capo_plus_fret(load_fixture):
    data = load_fixture("tab.example.json")
    _tab_note(data)["midi"] = 62  # would be right without the capo
    with pytest.raises(ValidationError, match="capo 2"):
        TabIR.model_validate(data)


def test_tab_two_notes_on_one_string(load_fixture):
    data = load_fixture("tab.example.json")
    notes = data["bars"][0]["events"][0]["notes"]
    notes[1] = copy.deepcopy(notes[0])
    notes[1]["role"] = "bass"
    with pytest.raises(ValidationError, match="one string"):
        TabIR.model_validate(data)


def test_tab_capo_range(load_fixture):
    data = load_fixture("tab.example.json")
    data["capo"] = 8
    with pytest.raises(ValidationError):
        TabIR.model_validate(data)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("melody", "notes", 0, "cents"), 60.0),
        (("melody", "notes", 0, "midi"), 128),
        (("melody", "notes", 0, "conf"), 1.5),
        (("tonic", "pc"), 12),
        (("key", "mode"), "lydian"),
        (("melody", "notes", 1, "ornament", "type"), "trill"),
    ],
)
def test_leadsheet_bad_values(load_fixture, path, value):
    data = load_fixture("leadsheet.example.json")
    node = data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(ValidationError):
        LeadSheet.model_validate(data)


def test_melody_must_be_sorted(load_fixture):
    data = load_fixture("leadsheet.example.json")
    notes = data["melody"]["notes"]
    notes[0], notes[1] = notes[1], notes[0]
    with pytest.raises(ValidationError, match="sorted"):
        LeadSheet.model_validate(data)


def test_melody_must_be_monophonic(load_fixture):
    data = load_fixture("leadsheet.example.json")
    data["melody"]["notes"][0]["offset"] = 13.0  # overlaps note 1 (onset 12.8)
    with pytest.raises(ValidationError, match="monophonic"):
        LeadSheet.model_validate(data)


def test_note_offset_after_onset(load_fixture):
    data = load_fixture("leadsheet.example.json")
    data["melody"]["notes"][0]["offset"] = 12.0
    with pytest.raises(ValidationError, match="offset"):
        LeadSheet.model_validate(data)


def test_ornament_discriminator(load_fixture):
    ls = LeadSheet.model_validate(load_fixture("leadsheet.example.json"))
    types = [n.ornament.type if n.ornament else None for n in ls.melody.notes]
    assert types == [None, "slide", "vibrato", "bend", "grace"]


def test_minimal_leadsheet_defaults():
    ls = LeadSheet.model_validate(
        {
            "audio": {"sha256": "ab", "duration_s": 30.0, "sr": 44100},
            "provenance": {"created_at": "2026-12-12T00:00:00Z"},
            "meter": {"beats_per_bar": 4},
            "tempo_bpm": 100.0,
            "grid": {"n_slots": 200},
        }
    )
    assert ls.schema_version == "1.0"
    assert ls.melody.notes == [] and ls.drone == [] and ls.tonic is None


# --- schema 1.1 (stage 5): texture names and capo search summary -------------------------------


@pytest.mark.parametrize(
    ("given", "want"),
    [
        ("melody_bass", "melody_bass_13"),
        ("fingerstyle", "fingerstyle_full"),
        ("melody_open_bass", "melody_open_bass"),
        ("arpeggio", "arpeggio"),
        ("fingerstyle_alt_bass", "fingerstyle_alt_bass"),
    ],
)
def test_texture_names_and_old_aliases(given: str, want: str) -> None:
    assert ArrangeOptions(texture=given).texture == want


def test_unknown_texture_rejected() -> None:
    with pytest.raises(ValidationError):
        ArrangeOptions(texture="strumming")


def test_tab_accepts_schema_1_0_and_1_1_and_defaults_to_1_2(load_fixture) -> None:
    data = load_fixture("tab.example.json")
    assert TabIR.model_validate(data).schema_version == "1.2"
    assert TabIR.model_fields["schema_version"].default == "1.2"
    data["schema_version"] = "1.1"
    TabIR.model_validate(data)
    data["schema_version"] = "1.0"
    del data["summary"]["capo_costs"], data["summary"]["capo_auto"]
    tab = TabIR.model_validate(data)
    assert tab.summary.capo_costs is None and tab.summary.capo_auto is False


def test_capo_costs_keys_are_capos(load_fixture) -> None:
    data = load_fixture("tab.example.json")
    tab = TabIR.model_validate(data)
    assert sorted(tab.summary.capo_costs or {}) == list(range(8))
    data["summary"]["capo_costs"] = {"9": 1.0}
    with pytest.raises(ValidationError):
        TabIR.model_validate(data)


# --- schema 1.2 (stage 6): grace technique, Indian-mode tabs --------------------------------------


@pytest.mark.parametrize("tech", ["grace:5", "slide_to", "vibrato", "bend:50", "grace:0"])
def test_stage6_techniques_accepted(tech: str) -> None:
    TabNote(string=2, fret=3, role="melody", midi=64, technique=tech)


@pytest.mark.parametrize("tech", ["grace", "grace:-1", "slide", "gamak"])
def test_unknown_techniques_rejected(tech: str) -> None:
    with pytest.raises(ValidationError):
        TabNote(string=2, fret=3, role="melody", midi=64, technique=tech)
