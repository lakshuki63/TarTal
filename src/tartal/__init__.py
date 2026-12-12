"""TarTal: any song to guitar tabs fitted to the player's hand.

Three blocks with a JSON contract between each pair (see docs/plan/01-interfaces.md):
listen (audio -> lead sheet), arrange (lead sheet + hand profile + level -> tab IR),
render (tab IR -> alphaTex / MusicXML / MIDI).
"""

__version__ = "0.1.0"
