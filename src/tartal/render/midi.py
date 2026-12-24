"""Tab -> Standard MIDI File, at the song's real times (the same clock as the alphaTex playback)."""

from __future__ import annotations

import io

from tartal.eval.notes import tab_notes
from tartal.schema import TabIR

STEEL_GUITAR = 25  # General MIDI program, 0-based
VELOCITY = {"melody": 100, "bass": 80}
OTHER_VELOCITY = 65


def render_midi(tab: TabIR) -> bytes:
    import pretty_midi

    pm = pretty_midi.PrettyMIDI(initial_tempo=tab.tempo_bpm)
    guitar = pretty_midi.Instrument(program=STEEL_GUITAR, name="Guitar")
    for n in tab_notes(tab):
        velocity = VELOCITY.get(n.role, OTHER_VELOCITY)
        guitar.notes.append(pretty_midi.Note(velocity, n.midi, n.onset, n.offset))
    pm.instruments.append(guitar)
    out = io.BytesIO()
    pm.write(out)
    return out.getvalue()
