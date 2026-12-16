# Stage 6b · Melody register (recognisability fix): summary

- Date: 2026-12-16 · Branch: `fix/melody-register` · Commit: the commit that adds this file
- Base: main `437c2ca` (stage 6 merged) · Config: `configs/levels.yaml` · hand 100 mm, scale 648 mm
- Songs: golden clip + S01-S10 (ids from the local manifest); tabs stay local

Why: at the end of stage 6 the owner could not recognise the tabs of the full songs, and 3 tests on local songs failed.

## Commands
```
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -q
uv run python scripts/levels_report.py --out 06b-melody-register
node scripts/check_alphatex.mjs <alphaTab-1.9.0>/package/dist/alphaTab.mjs data/results/06b-melody-register/*.alphatex
```

## What changed
| Part | Change | Where |
|---|---|---|
| Listen | beat gaps of 1.8 median beats or more are split into even beats (vocal songs) | `listen/beats.py::fill_missing_beats` |
| Listen | octave slips on sung notes are folded, only where pitch confidence is below 0.30 | `listen/instrumental.py::repair_vocal_octaves` |
| Arranger | one octave per phrase, chosen over the whole song; leaving the real register costs, also in the capo search | `arrange/register.py` |
| Arranger | melody on strings 1-3 at levels 1-3 and 1-4 at levels 4-5 | `configs/levels.yaml` |
| Hand cost | neck position is counted from the capo | `hand/costs.py::c_phys` |
| Level 3 | arpeggio fills 2 -> 1, fill weight 0.25 -> 0.5 | `configs/levels.yaml` |

`PIPELINE_VERSION` is now `listen-7`. The melody page (`<id>.melody.html`) now uses the whole neck, so it shows what Listen heard.

## Checks
- ruff, ruff format, mypy: clean (60 source files).
- CPU tests: **743 passed, 0 failed**, 12 deselected (GPU/slow). The 3 S06/S09 failures from stage 6 now pass.
- alphaTab 1.9.0: 66 report files and `tests/golden/golden.level3.alphatex`, 0 diagnostics.
- The golden lead sheet is unchanged. `golden.level3.alphatex` was regenerated (new register and fills).
- S01 level 1 with Indian mode on: note for note the stage 6 tab (76 notes, capo 0). With the default `auto` mode
  (Indian mode off for S01) it has the same notes as the 5b tab (74 notes, capo 1).
- GPU/slow tests: 11 passed, 1 skipped (includes the golden lead sheet).

## Results
Files: `monotonicity.csv`, `register.csv`, `timing.csv`, `capo_costs.csv`.

| Measure | Stage 6 | Now |
|---|---|---|
| S09 level 3: melody notes on strings 4-6 | 562 of 751 | 0 of 762 |
| S06 level 1: single notes folded / dropped | 162 / 18 | 37 / 0 |
| S09 level 1: single notes folded / dropped | 139 / 23 | 73 / 3 |

Stage 6 numbers are from its summary. S06 was arranged there with Indian mode on and here with `auto` (off), so that row
also contains the mode change.

- **Difficulty** rises from level 1 to 5 on every song (`monotonicity.csv`).
- **Timing:** `rests_kept` is 1.0 everywhere; the median onset error is 11.5-42 ms. The largest S06 error fell from 1.86 s to 68 ms.
- **Missing beats added:** S06 69, S09 34, and 10-13 on two other songs.

## Owner listening check
- `S04.melody.html` and `S06.melody.html`: recognisable, so Listen is good enough on these two songs.
- Level tabs: recognisable (owner, 2026-12-16). Asked about S04, S06 and S09 levels 1 and 3, S07 level 1, S03 level 1.

## What looks wrong / open
1. Some songs are still played a whole octave away from the recording, because the level has no room at the real pitch:
   S02 L1 and S03 L1-3 an octave lower, S07 L1-3 an octave higher.
2. S09 level 1 still folds 73 single notes, the most of any song.
3. Level 1 drops short notes by design (`min_note_s` 0.20): 58-89 % of the melody onsets are kept.
4. Unchanged from stage 6: weak raga filter on full songs, possibly eager bends at level 5, S10's meter, bhajans S04/S05
   not triggering drone mode.
