# Stage 7a · Evaluation metrics

- Date: 2026-12-21 · Branch: `feat/eval-metrics` (from `main` 4d3ef9f) · Commit: see `git log feat/eval-metrics`
- Status: done (Done-when 2/2)

## What was run

```
uv run tartal eval data/results/06b-melody-register --songs S01,S02,S06,S09,S10 --levels 1,3,5 \
    --out results/07a-eval-metrics/metrics.csv
```

- Tabs: the stage-6b tabs (`scripts/levels_report.py --out 06b-melody-register`, main at 4d3ef9f), profile 100 mm span, 648 mm scale, capo auto. Lead sheets from the cache via `tab.leadsheet_sha`.
- Songs: S01 (Indian vocal clip), S02 (Western piano clip), S06 and S09 (Indian full songs), S10 (Western pop). 15 tabs, ~12 s for the whole run on CPU.
- Sa annotations: none (Saraga access pending, no Sa by ear yet), so `sa_err_cents` is `nan`.
- Files: `metrics.csv` (one row per song × system × level × profile span), `metrics.monotonicity.csv` (one row per song).

## Metrics (definitions in `src/tartal/eval/metrics.py`)

| Column | Meaning |
|---|---|
| `raw_pitch`, `raw_chroma` | mir_eval raw pitch / chroma accuracy, top voice vs lead-sheet melody, 10 ms frames, notes as written |
| `note_pitch`, `note_chroma` | share of lead-sheet melody notes whose onset slot the tab's top voice plays with the same pitch / pitch class (length-independent) |
| `chord_coverage` | share of chord-bearing beats (label ≠ N, conf ≥ 0.45) where the sounding notes contain root + third (root only for sus/power) |
| `reach_80/100/120` | share of shapes (≥ 2 fretted notes) whose span in mm, recomputed on absolute frets, fits that hand span |
| `max_span_mm`, `moves`, `fast_moves` | largest stretch; 4-fret hand-frame moves; moves whose Fitts time > time since the last fretted event |
| `difficulty` | `eval.difficulty` with shapes recomputed from the notes (`difficulty_summary` = the tab's own shape fields) |
| `sa_err_cents`, `glides`, `glide_slide_rate` | Sa error (octave-folded) if annotated; playable glides and the share written as one-string slides |

## Key numbers

| Song | L | raw_pitch | raw_chroma | note_pitch | note_chroma | chord_cov | max span mm | fast moves | difficulty |
|---|---|---|---|---|---|---|---|---|---|
| S01 | 1 | 0.576 | 0.590 | 0.682 | 0.727 | 0.017 | 0.0 | 0 | 0.109 |
| S01 | 3 | 0.538 | 0.546 | 0.977 | 1.000 | 0.069 | 32.4 | 2 | 0.214 |
| S01 | 5 | 0.538 | 0.543 | 0.977 | 1.000 | 0.224 | 47.2 | 0 | 0.259 |
| S02 | 1 | 0.120 | 0.704 | 0.118 | 0.788 | 0.035 | 0.0 | 0 | 0.105 |
| S02 | 3 | 0.602 | 0.626 | 0.988 | 1.000 | 0.070 | 39.7 | 3 | 0.254 |
| S02 | 5 | 0.606 | 0.615 | 1.000 | 1.000 | 0.474 | 84.2 | 8 | 0.418 |
| S06 | 1 | 0.637 | 0.671 | 0.553 | 0.609 | 0.033 | 0.0 | 1 | 0.102 |
| S06 | 3 | 0.429 | 0.474 | 0.953 | 1.000 | 0.049 | 70.8 | 22 | 0.271 |
| S06 | 5 | 0.441 | 0.449 | 0.984 | 1.000 | 0.301 | 70.8 | 21 | 0.320 |
| S09 | 1 | 0.406 | 0.715 | 0.390 | 0.625 | 0.037 | 0.0 | 0 | 0.114 |
| S09 | 3 | 0.390 | 0.744 | 0.605 | 1.000 | 0.056 | 34.3 | 11 | 0.218 |
| S09 | 5 | 0.572 | 0.694 | 0.841 | 1.000 | 0.179 | 91.2 | 11 | 0.337 |
| S10 | 1 | 0.557 | 0.590 | 0.409 | 0.450 | 0.006 | 0.0 | 0 | 0.071 |
| S10 | 3 | 0.366 | 0.436 | 0.912 | 0.998 | 0.024 | 30.6 | 3 | 0.197 |
| S10 | 5 | 0.388 | 0.390 | 0.994 | 1.000 | 0.191 | 63.0 | 6 | 0.275 |

- **Monotonicity:** 1.0 on all 5 songs (difficulty strictly rises L1 → L3 → L5).
- **Reach:** every shape fits 100 and 120 mm; at 80 mm, S02 L5 0.952 and S09 L5 0.974 (all others 1.0).
- **Difficulty from notes vs the arranger's own shape fields:** equal on 11/15 tabs, max difference 0.006 (S02 L3). So the recomputation, which baselines will need, agrees with the arranger.
- **Glides:** only S09 has playable glides in its (auto-mode) lead sheet: 10, written as slides 0 % at L1 (no ornaments), 60 % at L3 and L5.

## What looked wrong / worth knowing

1. **Frame melody accuracy is low (0.37–0.64) even where every note is right.** At L3/L5 `note_chroma` is ~1.0, but the tab is silent for 10–51 % of the voiced frames: the arranger cuts each event at the next one (`arrange/events.py::retime`; one rhythm per event), so a bass/fill event shortens the written melody note, although the string keeps ringing on a real guitar. `raw_*` therefore measure "tune and written length"; `note_*` measure "tune". Both are reported (DECISIONS 2026-12-21).
2. **Level 1 loses notes on purpose:** `min_note_s` merges short notes (S10 L1 note_pitch 0.41, S06 L1 0.55). Expected trade-off, now measurable.
3. **Whole-song octave shifts show up as designed:** S02 L1 raw_pitch 0.12 vs raw_chroma 0.70; S09 L1–3 pitch ≪ chroma (BLOCKERS 2026-12-16).
4. **Chord coverage is low** (≤ 0.07 at L1–3, 0.18–0.47 at L5): melody-led textures rarely sound root + third on the beat. Expected at L1 (open bass only); worth a look in stage 8 against the baselines.
5. Sa error not measured (no annotations).

## Not done (from the spec's file list, not in Done-when)

- `render/midi.py` (tab → MIDI with pretty_midi) and `tartal render --midi`: not built. The metrics do not need it (`eval/notes.py` gives the timed notes). Needed for audio renders in the pilot study (stage 13).
- Parquet output: skipped, `pyarrow` is not installed (DECISIONS).

## Next steps

- Stage 8: run `tartal eval --system <name>` on baseline tabs; the metrics never read `shape`/`cost`, so baselines need only valid notes.
- Optional: Sa by ear for 2–3 Indian songs → `--sa-csv sa.csv` (`song,sa_hz`).
