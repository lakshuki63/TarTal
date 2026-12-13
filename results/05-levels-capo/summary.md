# Stage 5 · Levels, textures and capo search — summary

- Date: 2026-12-13 · Branch: `feat/levels-capo` (from main `1de2db1`) · Commit: the commit that adds this file
- Milestone: **met on S01**. The owner played the level-1 tab and called it "perfect" (`playtest.md`).

## What was run
```
uv run pytest                                   # 592 passed, 12 deselected
uv run pytest -m slow tests/unit/arrange        # 7 passed (4-minute timing, capo search)
uv run ruff check . && uv run ruff format --check . && uv run mypy   # clean
uv run python scripts/levels_report.py          # monotonicity.csv, capo_costs.csv, timing.csv
node scripts/check_alphatex.mjs <alphaTab 1.9.0 dist/alphaTab.mjs> data/results/05-levels-capo/*.alphatex
```
Profile: 100 mm span, 648 mm scale (the owner's span is not measured yet). Capo auto, texture auto.
Config: `configs/levels.yaml` (levels + textures), `configs/difficulty.yaml`.
Songs: golden clip, S01 (sung), S02 (piano, instrumental), S03 (instrumental clip).

## Done when
| Item | Result |
|---|---|
| Level monotonicity on golden + 3 real songs | Strict on S01 and S02. Ties with a written reason: golden L3 = L4 (no chords, so nothing to add); S03 L2 ≈ L3 (Δ 0.0003: the melody is an unbroken run of 16ths, so there are no free 8ths for fills). The test enforces strict whenever the harder level plays more notes. |
| Level 1: no barre, fret ≤ 5 (rel), melody on strings 1–3 | Pass on all songs, capo auto / 0 / 4 |
| Capo search in 0–7; forced capo 0 cost ≥ auto | Pass (`capo_costs.csv`) |
| Smaller `max_span_mm` never gives more shapes over a span | Pass: spans 130 → 70 mm, levels 3–5; voicings for a smaller hand are a subset |
| Owner played a level-1 tab end to end | S01, round 2: "perfect" |

## Key numbers
- **Difficulty** (L1 → L5): S01 0.109 → 0.256 · S02 0.104 → 0.340 · S03 0.088 → 0.312 · golden 0.080 → 0.180 (`monotonicity.csv`).
- **Capo search** chose capo 1 for S01 L1, 5 for S01 L2–5, 0/5 on S02, 0 on S03, 0/7 on golden (`capo_costs.csv`).
- **Speed** (4-minute song): < 0.4 s per capo; full 0–7 search 1–3.5 s. Voicing cache: one level-4 run went from 3.6 s to 0.33 s.
- **Timing fidelity** (`timing.csv`):
  - alphaTab's own playback model puts every bar start within **0.4 ms** of the recording's downbeat on S01, **1.6 ms** on S03 and golden, 18.8 ms on S02 (irregular beats).
  - Melody pauses kept: **100 %** at every level on every song (before the fix: 88–94 % on S01).
  - Median onset error 13–38 ms. This is mostly Listen's 16th-note grid (±62 ms at 120 bpm).
- **alphaTab 1.9.0**: 25 of 25 files parse with 0 diagnostics.

## What looked wrong (and what was done)
- **Round 1 playtest: every note had the same gap.** Causes: one integer tempo for the whole song; the L1/L2 8th-note merge (it filled rests and dropped notes); events lasting as long as the longer of melody and bass. Fixed with:
  - a tempo map (bar tempos, plus mid-bar corrections only when a beat would be > 20 ms off);
  - a lead-in rest bar, so viewer time = song time;
  - the time-based `min_note_s` merge;
  - the melody note setting the event length.
- **alphaTab 1.9.0 tempo syntax:** decimals work at a bar start (`\tempo 86.53`) but a mid-bar `{tempo X}` must be an integer. A decimal there fails to parse ("Group not closed").
- **Instrumental clips (S02, S03):** the melody is wrong in places (left-hand notes, octave slips). This is Listen's job and moves to a separate branch.
- `tile_leadsheet` (stage-4 helper) fails on S03: overlapping melody notes after tiling. Timing tests use golden and the synthetic song.

## Next steps
- Separate branch: melody for instrumental recordings (register split, octave repair), S02 beat/meter.
- Owner: measure the hand span; add more sung clips.
- Stage 6 (Indian music) builds on the textures (ornaments at level 5) and the tempo map.
