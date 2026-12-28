# Stage 12 · Benchmark

- Date: 2026-12-28 · Branch: `claude/project-thread-i3zfk7` · Code: `96c3f719991d` · Config hash: `a97c08120e16`
- Status: done for the 10 songs that exist; the plan asks for 20

## What was run

```
uv run --extra models tartal bench configs/benchmark.yaml      # owner's PC, 10 songs, 678 rows, none left out
```

- Songs: S01-S10 (8 Indian, 2 Western). S01-S03 are 30 s clips. **All ten are dev songs**, used while tuning the
  levels or checking the arranger, so nothing here shows how TarTal does on unseen songs.
- Systems: full, nohand (same arranger, reach in frets), chords only, naive transcribe-then-tab. Levels 1/3/5, scale 648 mm.
- Spans 80/100/120 mm are the main comparison. 60/70 mm are exploratory: they were added because stage 8 had already
  shown almost no mm-vs-frets effect at 80-100 mm.
- `run.json` has the settings and versions. After the run only the number of decimals for reach in the two LaTeX tables
  was changed; they were rebuilt from the committed CSVs.

## Main table (mean over 10 songs, each averaged over levels 1/3/5; 100 mm unless stated)

| System | melody, pitch class | melody, exact pitch | chord coverage | reach 80 | reach 100 | reach 120 | fast moves/min | difficulty | monotonicity |
|---|---|---|---|---|---|---|---|---|---|
| full | 0.869 | 0.688 | 0.125 | 1.000 | 1.000 | 1.000 | 2.6 | 0.207 | 1 |
| nohand | 0.869 | 0.688 | 0.124 | 0.999 | 1.000 | 1.000 | 2.2 | 0.199 | 1 |
| chords | 0.008 | 0.002 | 1.000 | 1.000 | 1.000 | 1.000 | 0.0 | 0.399 | 0 |
| naive | 0.503 | 0.435 | 0.054 | 0.419 | 0.575 | 0.620 | 53.2 | 0.994 | 0 |

## What the results support

- **Against naive transcription:** for a 100 mm hand 42 % of naive's shapes are out of reach, against 0 % for TarTal.
  Reach, fast moves and difficulty favour TarTal on 10 of 10 songs, melody (pitch class) on 9 of 10.
- **Levels work:** difficulty rises from level 1 to 3 to 5 on every song at 80 and 100 mm, and on
  9 of 10 at 120 mm (S07 has one step that does not rise).
- **Capo search:** chord coverage 0.125 vs 0.099 at capo 0 (7 songs better, 2 worse, 1 tie).
- **Indian handling** (8 songs, Listen's Indian mode forced on): 60 % of playable glides become slides vs 0 % with it off,
  but fast moves rise from 2.2 to 3.3 per minute and chord coverage falls from 0.125 to 0.112.

## What they do not support

1. **Millimetres instead of frets make no practical difference for 80-120 mm hands.** Counting frets already gives 99.9 %
   reach at 80 mm and 100 % from 100 mm. At 100 mm `full` is slightly harder than `nohand` (0.207 vs 0.199).
   At 60 mm there is a small effect: reach 1.000 vs 0.980 (better on 7 songs, equal on 3), difficulty 0.199 vs 0.236,
   paid for with chord coverage 0.103 vs 0.124. The paper should not claim more than that.
2. **TarTal's reach of 1.0 is by design**, not a finding: the span is a hard rule in the search. The informative number is
   how often the systems without that rule break it.
3. **Nothing is significant after the Holm correction, and nothing could be.** With 10 songs the smallest possible
   Wilcoxon p is 0.00195; times 54 main tests that is 0.105. The uncorrected p for the naive comparison is at that
   minimum, and effect sizes are at or near 1. With 20 songs the same tests can reach significance. The family was
   left as it was rather than narrowed after seeing the results.
4. **Melody accuracy is not measured against the real tune.** The reference is Listen's own lead sheet, so Listen's
   mistakes are invisible, and naive is scored against a melody it never saw.

## Bad examples for the discussion section

- **S03 and S07:** exact pitch only 0.33 with pitch class 0.86-0.88: much of the melody is played an octave away from the recording.
- **S02 (solo piano):** naive transcription beats TarTal on melody (0.94 vs 0.93 pitch class, 0.82 vs 0.70 exact), because
  its top note is the tune and level 1 drops notes on purpose. Level 1 pitch-class accuracy is 0.61 over all songs, against
  1.00 at levels 3 and 5.

## Files

- `main_table.csv`, `ablations.csv`, `stats.csv` (paired tests), `per_song.csv`, `summary.csv` (every metric per level and group)
- `figures/*.png`, also as PDF in `paper/figures/`; LaTeX in `paper/tables/{main,ablations}.tex`
- Raw rows: `data/results/12-benchmark/benchmark.csv` (local)

## Differences from the spec

- 10 songs instead of 20. No LM ablation (the tab LM was cut). No Saraga figure (no access to the data).
- Raw rows are CSV, not parquet (`pyarrow` is not a dependency).
- No `bench-v1` tag: every raw row carries the commit instead.
- No audio renders for name-that-tune: they belong to the pilot study and need `render/midi.py` from the website branch.
- The example figure differs little between levels because no chords were detected in the golden clip.

## Next steps

- Add 10 songs that were not used for tuning to `data/songs/manifest.csv` and rerun the same command. They count as test
  songs automatically and get their own rows.
