# Stage 4 · Arranger v1 (melody + bass) and alphaTex

- Date: 2026-12-12 · Branch: `feat/arranger-v1` · Commit: the stage-4 commit on this branch (`git log -1 feat/arranger-v1`)
- Machine: laptop CPU (native Windows 11, Python 3.11.9); no GPU used for arranging.
- Done-when: **7/7** (the owner confirmed the golden and S01 viewer pages render and play, and that the melody is recognisable).

## What was run

```
mingw32-make lint                                   # ruff + mypy: clean
mingw32-make test                                   # 516 passed, 8 deselected
uv run pytest -m slow tests/unit/arrange            # 3 passed (4-minute song < 2 s, levels 1/3/5)
uv run pytest tests/unit/arrange tests/unit/render --cov=tartal.arrange --cov=tartal.render   # 99 %
uv run --extra models tartal listen data/songs/<S01, S03>.mp3   # lead sheets for the real-song check
uv run python scripts/arrange_timings.py            # -> results/04-arranger-v1/timings.md
node scripts/check_alphatex.mjs <alphaTab 1.9.0 dist/alphaTab.mjs> tests/golden/golden.level3.alphatex data/results/04-arranger-v1/*.alphatex
```

Config: `configs/levels.yaml` (now with `bass_beats`, `melody_octave`, `missing_bass`), profile = average hand
100 mm, 648 mm scale, capo 0, texture `auto` (level 1 `melody_open_bass`, level 2 `melody_bass`, levels 3–5 → melody + bass).

## Key numbers

Full table: [timings.md](timings.md). Songs by manifest id; golden = the owner's own clip.

| | golden | S01 | S02 | S03 |
|---|---|---|---|---|
| events (30 s clip) | 81 | 139 | 121 | 128 |
| candidates per event, mean / max (level 5) | 2.0 / 5 | 4.3 / 14 | 3.6 / 16 | 2.9 / 11 |
| arrange time, level 1 / 3 / 5 (s) | 0.03 / 0.04 / 0.04 | 0.05 / 0.07 / 0.09 | 0.04 / 0.05 / 0.06 | 0.09 / 0.13 / 0.16 |
| melody coverage, all levels | 100 % | 100 % | 100 % | 100 % |
| notes shifted by an extra octave, level 1 | 1 | 0 | 11 | 4 |

- 4-minute song (S01 lead sheet tiled, 1206 events): 0.86 / 1.08 / 1.15 s at levels 1 / 3 / 5 (target < 2 s).
  Tiled golden: usually 0.2–0.3 s, with laptop-noise outliers near 1 s.
- alphaTab 1.9.0's own `AlphaTexImporter`: 13 / 13 files parse with 0 diagnostics (tempo, capo, tuning, sections and ties read back correctly).
- Effect of the two fixes made after the first real-song run (golden, level 1): notes octave-flipped one by one
  57 → 1 (whole-melody octave choice); "too fast" hand moves 22 → 1 (4-fret hand frame).

## What looked wrong

- S02 (instrumental, wide range) still needs 11 single-note octave shifts at levels 1 and 3: the melody spans more than
  the level's fret range. Capo/transposition search (stage 5) should fix most of them.
- The golden clip has no chords and 2 bass notes, so the golden tab exercises the bass logic very little.
  The synthetic test tune and S01–S03 cover it.
- Bass at levels 3–5 is re-struck on every beat when the chord persists (the texture allows every beat). That's fine for now;
  stage 5 textures decide sustain vs re-strike.
- `summary.difficulty` is a placeholder (mean of w.phys·c_phys + w.move·move, clamped at 0); stage 7a defines the metric.
- Tempo/meter come straight from the lead sheet: Beat This! reads the golden clip as 2/4.

## Next steps

Stage 5: textures (arpeggio/fingerstyle with `hand.shapes.voicings`), capo search, `subdiv_min`, level tuning and monotonicity.
