# Stage 5 playtest: level-1 tabs played by the owner

Milestone: the owner plays a level-1 tab of a real song from start to end.
Songs are named by manifest id. The tabs stay local in `data/results/05-levels-capo/`.

## Setup
- Command: `uv run python scripts/levels_report.py --span <mm> --scale <mm>` (capo auto, texture auto).
- Hand span: **pending** (frets 1+4, 1+5 and 2+6 on low E). Profile until then: 100 mm, 648 mm.

## Round 1 (2026-12-13): first tabs
| Song | Owner's verdict |
|---|---|
| S03 (instrumental clip) | Rhythm wrong: every note had the same gap and no pauses. Melody wrong. |
| S01 (sung) | Notes 100 % correct; tabs "almost correct" overall. |

Causes found:
- **One tempo for the whole song, rounded to an integer.** Playback ignored the song's tempo changes (golden played at 128 bpm against real bars of 120–125, about 1 s off by the end).
- **Level 1/2 8th-note merge** snapped every note to an 8th, filled rests and dropped notes. S03 became a uniform stream of 8ths.
- **Event length followed the longer of melody and bass**, so the melody rang over its pauses (S01: 88–94 % of pauses kept).
- **S03 is an instrumental clip.** Its "melody" comes from the background music (Listen's solo-instrument blocker), so no arranger fix can make it the tune. The playtest uses S01.

Fixes (all measured, `timing.csv`):
- **Tempo map.** Each bar gets the song's real tempo, with a mid-bar correction only when a beat would be more than 20 ms off. alphaTab's own playback model puts every bar start within 0.4 ms (S01) and 1.6 ms (S03, golden) of the recording's downbeat.
- **Lead-in rest bar.** It lasts until the song's first downbeat, so viewer time equals song time.
- **Level 1/2 keeps the song's rhythm.** A note closer than `min_note_s` (L1 0.20 s, L2 0.15 s) to the previous one is merged into it. No kept onset moves and no rest is filled.
- **The melody note sets the event length.** Pauses kept: 100 % at every level on every song.
- Melody onsets in the tab vs the song: median 20–25 ms on S01. The rest is Listen's 16th grid (±62 ms at 120 bpm).

## Round 2 (2026-12-13): after the timing fixes
Owner opened `S01.melody.html` and `S01.level1.html` (capo 1, frets 0–4).
| Song | Level | Owner's verdict |
|---|---|---|
| S01 | 1 | "nice, this is perfect": notes and timing match the song. **Milestone met on S01.** |

## Still open
- Instrumental clips (S03 Guzarish, S02 Für Elise): the melody comes from Listen's highest-note skyline. On S02 it takes the left-hand arpeggio when the right hand rests. S03 has octave slips (G6, B5, D6 in an E5–G5 line). S02's beats are irregular and its 3/8 is read as 2 beats per bar. A Listen fix goes on a separate branch (owner's choice, 2026-12-13).
- Hand span not measured yet. Tabs use the 100 mm / 648 mm default; at level 1 the shapes are single notes plus open bass, so the span does not bind.
