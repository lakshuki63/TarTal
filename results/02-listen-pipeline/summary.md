# Stage 2 · Listen pipeline: summary

- Date: 2026-12-12 · Branch: `feat/listen-pipeline` · Commits: `a5964c8` (pipeline), `6e64c17` (golden clip)
- Machine: RTX 3050 Laptop 6 GB, native Windows 11, Python 3.11.9, torch 2.5.1+cu124

## What was built
`listen(path) -> LeadSheet` and `tartal listen <audio> [--force step] [--out path] [--device]`.
Audio → Demucs htdemucs_6s stems → Beat This! (dbn=False) beats → RMVPE melody (vocals) or
Basic Pitch skyline (instrumentals) → chord recogniser + chroma confidence → Basic Pitch bass →
Krumhansl key → 8-bar sections → `data/cache/{sha}/leadsheet@1.0.json`. Each step is cached by
audio sha256 + step version, GPU memory is freed between models, and `on_progress(stage, fraction)`
is ready for the backend.

## Commands run
```
mingw32-make lint                      # ruff + ruff format --check + mypy: clean
mingw32-make test                      # 124 passed, 5 deselected (gpu/slow)
uv run --extra models pytest -m "gpu or slow"     # 5 passed (incl. golden test, twice on fresh caches)
uv run --extra models tartal listen data/songs/<S02 file>     # cold run, then cached run
uv run --extra models python scripts/listen_timings.py           # -> timings.md
TARTAL_UPDATE_GOLDEN=1 uv run --extra models pytest -m "gpu or slow" tests/unit/listen/test_golden.py
```
Config: Demucs segment 7.8 s, shifts 0; RMVPE voicing threshold 0.03 (applied after caching raw
salience); note split at 70 cents, min note 60 ms; chord spans < ½ beat merged; fallback to
Basic Pitch where a section's voiced ratio < 0.2.

## Key numbers
- Tests: 124 CPU (80 new in `tests/unit/listen/`) + 5 GPU/slow, all passing.
- Cache hit: 0.04–0.05 s inside the pipeline; 1.41 s for the whole `tartal listen` command (target < 2 s).
- Cold run on 30 s clips: 30.6–35.5 s; peak VRAM 619 MB (Demucs). Per step: [timings.md](timings.md).
- Golden clip (`tests/fixtures/golden.wav`, owner's 25 s fingerstyle guitar recording): valid lead
  sheet; 127.7 bpm, 2 beats/bar, E major, 79 melody notes, no chords, 2 bass notes. Same output on
  two fresh-cache runs. The golden lead sheet is generated from it.
- Synthetic check (D–A–Bm–G at 96 bpm), before the clip existed: chords exact, 96.8 bpm, D major,
  melody 45/45 notes with the right pitches.
- S02 (Western piano): chords A:min ↔ E:maj correct; melody opens E D♯ E D♯ E B D C (correct).

## Done when: 5/5
- [x] `tartal listen tests/fixtures/golden.wav` writes a valid lead sheet.
- [x] Cache hit < 2 s · [x] unit tests · [x] 3 real songs timed · [x] golden lead sheet + golden test.

## What looked wrong
- RMVPE (a vocal model) on solo piano tracked left-hand notes: fixed by using Basic Pitch's skyline when the vocals are silent.
- Solo piano lands in Demucs's `piano` stem, not `other`: the melody and fallback now use the loudest of other/piano/guitar.
- Key: S02 → E minor (should be A minor). The plain Krumhansl profile is fooled by the dominant. Stage 6/eval should revisit.
- Meter: S02 (3/8) → 2 beats/bar from Beat This! downbeats.
- The skyline melody still lets left-hand onsets through when the right hand rests (e.g. S02 bar 2).
- The S03 clip has no singing: its melody comes from Basic Pitch on `other`. Use a vocal section for the 20-song set.
- 1–2 pickup notes before the first downbeat are dropped (warning in the lead sheet).
- Golden clip: there are no chords or bass because the recording has almost no low end (0.4 % of
  energy below 200 Hz; every detected note is MIDI 63–86), probably the phone recorder's
  high-pass filter. Also, `htdemucs_6s` spread the solo guitar over vocals/other/piano (guitar
  stem ≈ 0). A solo-instrument mode (analyse the full mix when drums and bass are silent) is
  planned for stage 6/7a.

## Next steps
- Optional: re-record the golden clip in a raw/music recorder mode so bass and chords are captured; regenerate with `TARTAL_UPDATE_GOLDEN=1`.
- Stage 3 (hand model) doesn't depend on this; stage 4 reads these lead sheets.
- Stage 6: Sa/tonic, voicing threshold tuning, ornaments from the cached raw f0 (`melody@…npz`).
