# Stage 3 · Hand model — summary

- Date: 2026-12-12 · Branch: `feat/hand-model` (from main `89ce0de`) · Commit: the stage-3 commit on this branch
- Config: `configs/levels.yaml` (levels 1–5), `configs/shapes/*.yaml`, `configs/guitars.yaml` (unchanged)

## Commands run
```
mingw32-make lint                                   # ruff + format + mypy: clean
mingw32-make test                                   # 237 passed, 5 deselected (gpu/slow)
uv run pytest tests/unit/hand --cov=tartal.hand     # 113 passed, coverage 99 %
uv run python scripts/span_table.py                 # -> span_table.csv
```

## Done when (8/8)
| Check | Result |
|---|---|
| `span_mm([1,5],650)`, `[12,16],650`, `[1,5],600` | 126.57, 66.97, 116.83 mm (targets 126.6 / 67.0 / 116.8 ± 0.1) |
| F barre `1 1 2 3 3 1`, 100 mm hand | level 1 fails (`4 fingers > max 3`, `barre at fret 1 not allowed`); level 4 passes |
| Open C `0 1 0 2 3 x` | level 1 passes; 3 fingers, no barre |
| Same pattern, 80 mm hand | abs frets 1–5 fail (span 126 mm); abs 12–16 (rel 5–9, capo 7) pass (67 mm) |
| Capo | rel 2–6 + capo 3 measured on abs 5–9 (100.1 mm, not 119.1 mm) |
| Fitts | 0 for no move; grows with D and as dt shrinks; an open-string event costs 0, keeps the position and its time counts as free time |
| Hypothesis | span ≥ 0, monotone in fret distance, shrinks up the neck (3 properties) |
| Coverage of `hand/` | 99 % (318 statements, 1 missed) |

## Key numbers
Span of a 4-fret stretch (`span_table.csv`, mm):

| Frets | L = 580 | 628 | 648 | 650 |
|---|---|---|---|---|
| 1–5 | 112.9 | 122.3 | 126.2 | 126.6 |
| 5–9 | 89.6 | 97.1 | 100.1 | 100.5 |
| 12–16 | 59.8 | 64.8 | 66.8 | 67.0 |

The same shape needs ~1.9× more hand at the nut than at the 12th fret, and a 3/4 guitar saves ~11 % against a 650 mm classical.

Voicings found for a 100 mm hand, standard tuning, no capo (no melody constraint):

| Level | C | F | F#m |
|---|---|---|---|
| 1 | 5 | 2 | 2 |
| 3 | 6 | 4 | 4 |
| 5 | 11 | 11 | 9 |

## What looked wrong / limitations
- The spec's barre rule (≥ 2 notes on the lowest fret) made open A, Em and E5 count as barres and fail level 1. Changed: a barre is used only when more than 4 notes are fretted.
- Simple count + span model: no finger order and no per-finger stretch (e.g. finger 1–4 reach vs 2–3). Stated as a limitation for the paper.
- Fitts coefficients are the defaults (a = 0.10 s, b = 0.12 s/bit); `scripts/fit_fitts.py` is ready for the owner's timed moves.
- Level 2/4 values are interpolated between the spec's levels 1/3/5; stage 5 tunes them.

## Next steps
- Stage 4: Viterbi over `voicings()` candidates using `w.phys*c_phys + w.move*c_move + c_music`; carry hand position and time since the last fretted note in the state.
- Owner: measure hand span (frets 1+4 / 1+5 / 2+6); optionally record timed moves for `fit_fitts.py`.
