# Stage 6 · Indian-music features: summary (WIP)

- Date: 2026-12-15 · Branch: `feat/indian-music` · Commit: the `wip:` commit that adds this file
- Config: `configs/indian.yaml`, `configs/levels.yaml` · hand 100 mm, scale 648 mm
- Songs: golden clip + S01-S10 (ids from the local manifest). Indian: S01, S03-S09. Western: S02, S10.

**Status: work in progress.** The features run, but the owner finds the tabs of the new full songs not
recognisable, and 3 tests on local songs fail.

## Commands
```
mingw32-make lint
uv run pytest -q
uv run --extra models pytest -q -m "gpu or slow"
uv run --extra models python scripts/indian_report.py
node scripts/check_alphatex.mjs <alphaTab-1.9.0>/package/dist/alphaTab.mjs <files>
```

## Checks
- ruff, ruff format, mypy: clean (59 source files).
- CPU tests: **722 passed, 3 failed**, 12 deselected. GPU/slow: 11 passed, 1 skipped.
- alphaTab 1.9.0: 36 generated files, 0 diagnostics.

The 3 failures are in `tests/unit/arrange/test_levels_capo.py`, which loops over locally cached songs (CI has none):

| Test | Song | Failure |
|---|---|---|
| `test_monotone_on_real_songs` | S06 | difficulty L3 0.2071 > L4 0.1991 |
| `test_monotone_on_real_songs` | S09 | difficulty L2 0.1812 > L3 0.1330 |
| `test_level_1_limits` | S06 | melody onsets 0.12 s apart (limit 0.2 s) |

Both inversions remain with Indian mode off in Listen and the arranger (S06 identical; S09 L2 0.1623 > L3 0.1302).
The onset gap is on a lead sheet with Indian mode off: no beats were detected from 7.66 to 18.88 s, so the grid stretches.

## Done when: 2 of 6 done, 3 partial, 1 blocked
| Item | State |
|---|---|
| Synthetic f0 tests (steady, glide, vibrato, Sa within 20 cents) | done |
| Sa-capo: F# -> 2, D or A -> 0 | done |
| Drone on a bhajan/classical track, not on Western pop | partial: S09 (film song) 42 %, S10 3 % and off; bhajans S04 0 % and S05 7 % do not trigger |
| Glides on one string | partial: metric works on real songs; the golden clip has no glides to measure |
| 5 Indian songs at levels 1 and 3 with notes | partial: 8 songs arranged; per-song notes pending |
| Sa error on 2 Saraga tracks | blocked: no access. `scripts/eval_tonic.py` is tested on fake files only |

## Numbers
- **Sa** (`sa.csv`): no ground truth yet. Same pitch class as the Krumhansl key on 6 of 8 Indian songs; differs on
  S01 (D vs A) and S06 (D# vs G), which also have the lowest confidence (0.009, 0.017).
- **Drone** (`drone.csv`): auto mode needs drone share > 0.3 and a held tone. Only S09 triggers.
- **Ornaments** (`ornaments.csv`): 3-10 slides per sung Indian song; S03 (instrumental) has none.
- **Slides** (`slides.csv`): share of glides written as slides: L3 0.4-1.0, L5 0.8-1.0, L1 0 by design.
- **Timing** (`timing.csv`): `rests_kept` 1.0 everywhere. Median onset error 12-41 ms; S06 has one 1.86 s outlier.

## What looked wrong
1. **Tabs not recognisable (owner).** Measured:
   - a few out-of-range notes make the arranger shift the whole melody down an octave, onto low strings
     (S09 L3: 562 of 751 melody notes on strings 4-6);
   - at level 1, notes are folded by octaves one at a time, which breaks the contour (S06: 162 notes moved, 18 dropped;
     S09: 139 moved, 23 dropped);
   - the vocal melody itself has octave leaps (5-6 % of steps on S06/S09), and breaks use accompaniment notes.
   Not yet known: how much comes from Listen and how much from the arranger.
2. **The raga filter is weak on full songs:** 8-10 pitch classes pass the 2 % rule on S04-S09.
3. **Bends may be too eager** at level 5 (S04 14, S06 18, S08 22).
4. **S10** was read as 6 beats per bar at 187.5 bpm, which looks wrong.

## Next steps
1. Recognisability fix on its own branch: choose the register from the p10-p90 range, keep the melody on strings 1-3
   (4 only at L4-5), fold whole phrases, capo for high voices at L1, octave-slip repair on vocals.
2. In the same branch: S06/S09 level tuning and beat gaps in rubato intros.
3. Owner: Sa by ear, listening notes, Saraga access.
