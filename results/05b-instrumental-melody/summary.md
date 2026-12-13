# fix/instrumental-melody: melodies and beats for instrumental songs

Follow-up to stage 5 (BLOCKERS 2026-12-13): on instrumental clips the melody comes from Basic
Pitch's highest-note skyline, which took S02's left hand, kept S03's octave slips, and S02's
beats were irregular with 3/8 read as 2 beats per bar. Songs by manifest id; tabs stay local.

## What was run
- Base: main `be6adc6` (stage 5 merged). Lead sheets rebuilt from the cached model steps (no
  GPU): `uv run --extra models tartal listen data/songs/<file>` → `PIPELINE_VERSION` `listen-5`.
- `uv run python scripts/levels_report.py --out 05b-instrumental-melody` (100 mm, 648 mm,
  capo auto, texture auto) → `monotonicity.csv`, `capo_costs.csv`, `timing.csv` here; tabs and
  viewer pages (`<id>.melody.html`, `<id>.level<N>.html`) in `data/results/05b-instrumental-melody/`.
- `node scripts/check_alphatex.mjs` (alphaTab 1.9.0): all 12 S02/S03 files load, 0 diagnostics.

## What changed (instrumental songs only; vocal songs are untouched)
| Fix | Where | How |
|---|---|---|
| Lower hand kept out of the melody | `listen/instrumental.py::register_floor`, `bass.top_line(floor=)` | empty pitch band (≥ 2 semitones) between two registers an octave apart, each ≥ 15 % of note time; Otsu score, lowest band within 1 % of the best |
| Octave slips folded | `instrumental.fold_octaves`, `top_line(fold=)` | a note > 7 semitones from both neighbours the same way, landing within 4 of one after ±12, is folded (never the first/last note) |
| Irregular beats rebuilt | `beats.irregular`, `beats.regularise_beats` | > 15 % of beat gaps off the local median by > 25 % → keep the detected downbeats (pickups dropped, missed bar lines split), beats per bar from the note pulse measured bar by bar, beats spaced evenly in each bar |
| Meter override | `listen(beats_per_bar=)`, `tartal listen --beats-per-bar N` | in the lead-sheet cache key (`provenance.models["meter"]`) |

## Results
| Song | Before | After |
|---|---|---|
| S02 (solo piano) | 113 notes down to MIDI 40, left-hand A2/E3/A3 runs in every right-hand rest; 2 beats/bar, beat gaps 0.20-1.62 s | 85 notes, range 59-77, opening reads E D# E B D C A, C E A B, E G# B C; 3 beats/bar on the detected bar lines; floor MIDI 58 |
| S03 (instrumental clip) | slips G6 (91), B5 (83), D6 (86) in an E5-G5 line | folded to 79, 71, 74; 113 notes, same onsets; beats regular, so untouched |
| S01, golden | | melody identical note for note; difficulty and timing rows identical |

- `timing.csv`: rests kept 1.0 on every song and level; S02 melody onset error median 31 ms,
  max 73 ms (the 16th grid at its tempo).
- `monotonicity.csv`: no level is easier than the one below.
- Tests: 622 CPU tests (+30: `tests/unit/listen/test_instrumental.py`, 4 pipeline tests with a
  rubato 3/8 fake piano); ruff, mypy clean.

## What looks wrong / open
- S02's two-note pickup (E D#) before the first downbeat is dropped, as on every song (Listen
  starts at the first full bar).
- S02's beat is the eighth note, so the tab shows 3/4 bars, not 3/8 (same rhythm, same playback).
- Meter from the note pulse is only used on instrumentals with irregular beats; a compound 6/8
  is read as 3 beats of 2 (use `--beats-per-bar 2`).
- **Owner listening check pending**: `S02.melody.html`, `S03.melody.html` and level 1.
