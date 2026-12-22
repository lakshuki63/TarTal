# Stage 8 · k-best search and baselines

- Date: 2026-12-22 · Branch: `feat/rerank-baselines` (from `main` 31bc9e8) · Commit: see `git log feat/rerank-baselines`
- Status: done (Done-when 5/5, without the LM parts)
- LM re-ranking is not built: stage 7b (tab LM) is cut. k-best is used for alternative versions only.

## What was run

```
uv run tartal arrange <leadsheet> --system naive --audio <song>   # once per song: caches the notes
uv run python scripts/systems_report.py systems --workers 6       # systems.csv, ~46 s
uv run python scripts/systems_report.py kbest --songs golden,S06,S10   # kbest.csv, run alone
```

Songs: golden, S01, S02, S06, S09, S10 (all used while tuning: dev songs). Levels 1/3/5, scale 648 mm,
capo search on for `full` and `nohand`. `full`/`nohand` at 80 and 100 mm spans; `chords`/`naive` do
not depend on hand or level. 108 rows in `systems.csv`.

## Systems, level 5, mean over 6 songs

| System | span mm | note_pitch | note_chroma | chord_cov | reach_80 | reach_100 | max span mm | fast moves | difficulty | monotonicity |
|---|---|---|---|---|---|---|---|---|---|---|
| chords | any | 0.001 | 0.004 | 1.000 | 1.000 | 1.000 | 66.7 | 0 | 0.365 | 0 |
| naive | any | 0.400 | 0.457 | 0.046 | 0.282 | 0.469 | 419.0 | 115.5 | 0.969 | 0 |
| nohand | 80 | 0.949 | 1.000 | 0.270 | 0.993 | 1.000 | 97.3 | 7.3 | 0.311 | 1 |
| full | 80 | 0.949 | 1.000 | 0.251 | 1.000 | 1.000 | 70.8 | 8.0 | 0.293 | 1 |
| nohand | 100 | 0.949 | 1.000 | 0.270 | 0.993 | 1.000 | 97.3 | 7.3 | 0.288 | 1 |
| full | 100 | 0.949 | 1.000 | 0.274 | 0.988 | 1.000 | 91.2 | 8.2 | 0.299 | 1 |

Max span is the largest over the songs; chord coverage is a mean over 5 songs (golden has no chords).

## k-best (k = 20, capo 0, best of 3 runs)

- Search over the whole song plus building two tabs: 0.3-1.4 s on S06 (272 s) and S10 (264 s); slow
  test on a synthetic 4-minute song passes its 5 s limit. A single run on a busy laptop can take
  several times longer.
- One section (P3) changed: the versions differ from the default in a median of 1-3.5 events.

## Checks

- Default arranger output is byte-identical before and after the refactor: 33 tabs (golden + S01-S10, L1/3/5).
- 1012 CPU tests and 10 slow arranger tests pass; alphaTab 1.9.0 parses 84/84 tabs with no diagnostics.

## What looked wrong / worth knowing

1. **Millimetres barely beat frets on these songs.** At 100 mm neither system writes an unreachable
   shape. At 80 mm `nohand` does so only at level 5 on S09 (2.5 % of shapes) and S10 (1.9 %); `full`
   never does. At levels 1 and 3 reach is 1.0 for both. The stretch cost already keeps shapes small.
   The paper cannot claim a large effect from this data. Stage 12 should look at smaller spans,
   longer scales or chord-heavy textures, chosen before seeing results.
2. `full` is not better on every metric: at 100 mm it is slightly harder than `nohand` (0.299 vs
   0.288, mostly S02), since a larger hand makes stretches cheap.
3. **Naive** misses the tune on dense mixes (note_chroma 0.26-0.35 on S06/S09/S10, 0.94 on solo piano
   S02): its top note is often not the melody. About half its shapes exceed 100 mm.
4. **Chords only** has coverage 1.0 by construction. On golden the tab is empty (no chords detected);
   `reach_rate` counts a tab without shapes as 1.0, so the reach means include that.
5. **Alternatives are often near-copies**: on S10 L3 the median version changes 1 of 49 events. For
   "give me another version" a diversity rule is needed (not built).
6. The k-best search can find a path slightly cheaper than the default (S06 P3: 0.53 lower at L3, 0.19
   at L5), because Viterbi approximates the hand state. The default stays the Viterbi path.

## Differences from the spec

- No LM scoring, `--no-lm` or `--frets-not-mm` (same as `--system nohand`).
- The default tab is still found over the whole song, not committed phrase by phrase.
- `nohand` uses a fixed limit of 4 frets for every player.

## Next steps

- Stage 9: serve `arrange` and `alternatives` from the API.
- Stage 12: fix hand spans, scales and textures for mm vs frets before running; flag empty tabs in the reach mean.
