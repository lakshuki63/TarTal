# Day 2 · Listen pipeline

**Branch:** `feat/listen-pipeline` · **Session:** `claude -n listen` · **Depends on:** day 1

## Goal
One function, `listen(path) -> LeadSheet`, that writes `leadsheet.json` (schema in 01-interfaces §1) and caches each step by audio hash. Western-generic for now; Indian enrichments come on day 6.

## Inputs / outputs
- In: any audio file ≤ 20 MB, ≤ 6 min (longer gets trimmed with a warning in research mode, rejected in API mode).
- Out: `data/cache/{sha}/leadsheet@1.0.json` plus per-step cache files. CLI: `tartal listen song.mp3 [--force step]`.

## Files to create
`src/tartal/listen/audio.py` (ffmpeg → 44.1 kHz stereo WAV and 16 kHz mono where needed; sha256), `separate.py`, `beats.py`, `melody.py` (RMVPE f0 at 10 ms hop), `notes.py` (f0 → notes, generic), `chords.py` (+ confidence), `bass.py`, `tonic.py` (simple key/tonic for now), `sections.py`, `pipeline.py`, `cache.py`, `gpu.py` (context manager that frees memory), tests in `tests/unit/listen/`.

## Steps
1. `cache.py`: `Cache(sha).get_or_compute(step, version, fn)`; JSON for small things, `.npz` for arrays, WAV for stems. Atomic writes (temp file + rename).
2. `audio.py`: ffmpeg subprocess with timeout; reject non-audio via `ffprobe`; return `AudioInfo`.
3. `separate.py`: Demucs `htdemucs_6s`; keep `vocals`, `bass`, `other`, `piano`, `guitar`, `drums`; configurable `segment`, `device`. Use the `gpu.py` context manager.
4. `beats.py`: Beat This! `File2Beats(checkpoint_path="final0", device=..., dbn=False)` on the full mix. Build `beats[]` with bar and position from downbeats; estimate `beats_per_bar` as the mode of beats between downbeats; tempo = median inter-beat interval.
5. `melody.py`: RMVPE on the vocal stem (16 kHz), voicing threshold as a parameter (default 0.03, tune on day 6). Save f0, confidence, time axis.
6. `notes.py`: generic segmentation. Median-filter f0 in cents; split where the pitch jumps > 70 cents or voicing drops; drop notes < 60 ms; note pitch = median of the steady part, `cents` = residual. Quantise onset/offset to the slot grid using local beat period (interpolate between beats). Leave `ornament = null` for now; keep raw f0 cached for day 6.
7. Vocal-silence fallback: if a section's voiced ratio < 0.2, run Basic Pitch on the `other` stem for that section, keep the top note per onset, mark `source_by_section`.
8. `chords.py`: run the recogniser on the mix minus vocals (sum of non-vocal stems). Confidence per span = 0.6 × cosine(chroma of harmonic stems, chord template) + 0.4 × stability (1 if span ≥ 1 beat, scaled down for shorter). Merge spans shorter than half a beat into neighbours. Map labels to `root_pc`, `quality`, `pcs`, `bass_pc`.
9. `bass.py`: Basic Pitch on the bass stem; keep the lowest note per onset, MIDI 28–55; quantise to slots.
10. `tonic.py` (generic): Krumhansl key profile on chroma for Western; store `tonic.pc`, `key.mode`, `allowed_pcs`. Day 6 replaces this for Indian songs.
11. `sections.py`: fixed 8-bar phrases `P1..Pn`; label repeats A/B/C by comparing chord sequences (edit distance ≤ 2).
12. `pipeline.py`: orchestrates steps in order, frees GPU between steps, logs per-step seconds, emits progress callbacks (`on_progress(stage, fraction)`) for the backend.

## Tests / done when
- [ ] `tartal listen tests/fixtures/golden.wav` writes a valid lead sheet (schema validation passes).
- [ ] Second run is a cache hit and takes < 2 s.
- [ ] Unit tests: slot quantisation with tempo drift; chord-span merging; note segmentation on a synthetic f0 (sine sweep + steps); sha stability.
- [ ] Runs on 3 real songs; per-step timings noted in `results/02-listen-pipeline/timings.md`.
- [ ] Golden lead sheet committed as `tests/golden/golden.leadsheet.json`; golden test compares with tolerances (melody notes ±1 slot, same pitches).

## Licence notes
Beat This! `dbn=False`. Chord recogniser weights licence still to confirm (see register). No madmom anywhere.

## Risks and cuts
- Demucs too slow on 4 GB: run on CPU in the background while you write day 3 code; cache means once per song.
- Beat This! downbeats wrong on Indian tala: expected; day 6 lets the user set `sam_beat` and tala.
- Cut: sections can stay fixed 8-bar blocks without A/B labels.

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/01-interfaces.md (§1 lead sheet, §8 cache) and docs/plan/stages/02-listen-pipeline.md.
Plan the listen pipeline: one listen(path) -> LeadSheet function plus `tartal listen` CLI, each step cached
by audio sha256 and model version, GPU memory freed between models, progress callbacks for the future
backend. Use Beat This! with dbn=False. Write unit tests with synthetic signals first, then a golden test on
tests/fixtures/golden.wav. Keep Indian-specific logic out (day 6) but keep raw f0 cached for it.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/02-listen-pipeline/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
