# TarTal — current context

> Read by `/start-task` before every stage. Rewritten (not appended) by `/finish-task` so it always describes the system **as it is now**. Keep it under ~150 lines; history belongs in DONE.md.

_Last updated: 12 Dec 2026, after stage 4 (arranger v1, done) · by: the stage 4 session_

## Where we are
- Stages 1–3 merged to main (PR #1–#3). Stage 1 owner tasks remain (17 more songs, emails).
- Stage 4 (arranger v1 + alphaTex + viewer) is **done** on `feat/arranger-v1` (pushed, PR to open/merge). **Next: Stage 5 · Levels, textures and capo search** (`/start-task 5`) after the owner merges stage 4.
- Songs: `data/songs/manifest.csv` has S01 (Hindi, vocals), S02 (Western solo piano), S03 (Hindi, instrumental-ish: vocal stem near-silent), all 30 s clips. Lead sheets for golden, S01, S02, S03 are cached in `data/cache/`.

## Environment
- GPU: RTX 3050 Laptop **6 GB** (driver 610.91) → 6 GB settings (Demucs segment 7.8 s). Smoke peak 619 MB.
- OS: **native Windows 11**, repo at `D:\12345\TarTal`. No WSL Ubuntu yet; needed before stage 9 (RQ needs fork).
- Python 3.11.9 (uv-managed `.venv`), torch 2.5.1+cu124, CUDA 12.4.
- `make` is not installed: use `mingw32-make <target>` or the `uv` commands directly.
- ffmpeg 9.1 installed via winget (on PATH in new shells); `listen/audio.py` uses it for m4a/mp4.
- Node 24 available (only for `scripts/check_alphatex.mjs`; alphaTab 1.9.0 npm tarball unpacked in the session scratchpad, re-download per the script header).
- Weights: `~/.cache/tartal/weights/rmvpe.pt` (SHA-256 pinned in `scripts/fetch_weights.py`); Demucs and Beat This! in `~/.cache/torch/hub/checkpoints/`; Basic Pitch and chord weights ship inside their packages. Override with `TARTAL_CACHE_DIR`.

## Module map (what exists and its entry point)
| Module | Status | Entry point | Notes |
|---|---|---|---|
| `schema/` | **done** (v1.0) | `LeadSheet`, `HandProfile`, `ArrangeRequest`, `TabIR` | `extra="forbid"`; validators listed below |
| `listen/` | **done** (generic, Western) | `listen(path, force=, on_progress=, device=, mode=, cache_root=, backend=) -> ListenResult` in `pipeline.py` | model wrappers lazy-import the `models` extra; pure helpers: `grid.time_to_slot/slot_to_time`, `notes.segment_notes/quantise_notes`, `chords.parse_label/merge_short_spans/quantise_chords`, `bass.bass_line/top_line`, `tonic.estimate_key`, `sections.build_sections`, `beats.build_beats`; `Cache`; `gpu_step` |
| `config.py` / `paths.py` | done | `load_config(name)`, `scale_length_mm(guitar)`; `cache_dir()`, `weights_dir()`, `data_dir()` | |
| `hand/` | **done** | `geometry.{fret_pos_mm,span_mm,fret_width_mm,event_span_mm}`, `fingering.finger(notes, capo)->Fingering`, `rules.check(notes, capo, profile, level_cfg, melody=None)->list[str]`, `costs.{c_phys,c_move,c_music}` + `EventContext`, `fitts.{hand_position,move_time,fit_fitts}`, `levels.{load_levels,level_config}`, `shapes.{load_shapes,expand_shapes,voicings}` | pure; only YAML loading (levels, shapes). Notes = `(string, fret_rel)` tuples |
| `arrange/` | **done** (v1: melody + bass) | `arranger.arrange(ls, profile, level, options=None) -> TabIR`; `events.build_events(ls) -> list[Event]`; `candidates.candidates(ev, profile, cfg, capo, texture) -> list[Candidate]`; `viterbi.viterbi(local, trans) -> (path, cost)`; `arranger.frame_move`, `choose_melody_octave`, `resolve_texture`; `synthetic.tile_leadsheet` | pure, deterministic; capo `auto` → 0 until stage 5 |
| `indian/` | not started | | |
| `render/` | **done** (alphaTex + HTML) | `alphatex.render_alphatex(tab, title='')`, `split_duration`, `ALPHATAB_VERSION = "1.9.0"`; `html.render_html(tab, title)`, `viewer_page(alphatex_or_None, title)`; template `render/viewer.html` | viewer loads alphaTab from jsDelivr (needs internet) |
| `lm/` | not started | `LMScorer.score(tokens)` | optional |
| `eval/` | not started | `tartal eval`, `tartal bench` | |
| `api/` | not started | FastAPI app | |
| `agent/` | not started | | |
| `web/` | not started | Next.js | |
| `cli.py` | partial | `tartal --version`, `listen`, `arrange`, `render`; `eval/bench` are stubs that exit 1 naming their stage | |

## How to run (only commands that work today)
- `uv sync` (core + dev, as CI) · `uv sync --extra models` (GPU stack)
- `uv run pytest` (or `mingw32-make test`) → 516 CPU tests · `uv run pytest -m slow tests/unit/arrange` → 4-minute timing test · `uv run pytest tests/unit/hand --cov=tartal.hand` → 113 tests, 99 % · `uv run --extra models pytest -m "gpu or slow"` → 5 GPU tests (incl. golden)
- `uv run --extra models tartal listen song.mp3 [--force step|all] [--out x.json] [--device cpu]` → `data/cache/{sha}/leadsheet@1.0.json` (steps: audio, separate, beats, melody, chroma, chords, bass, fallback_notes)
- `uv run --extra models python scripts/listen_timings.py` → `results/02-listen-pipeline/timings.md` (fresh cache in `data/results/02-listen-pipeline/`)
- `TARTAL_UPDATE_GOLDEN=1 uv run --extra models pytest -m "gpu or slow" tests/unit/listen/test_golden.py` → regenerates `tests/golden/golden.leadsheet.json`
- `uv run ruff check . && uv run ruff format --check . && uv run mypy`
- `uv run --extra models python scripts/fetch_weights.py`
- `uv run --extra models python scripts/smoke_models.py [songs...] [--trim 60]` → `results/01-setup/smoke.md`
- `uv run tartal --version`
- `uv run tartal arrange <leadsheet.json> --level 1..5 --span 100 --scale 648 [--capo auto|0-7] [--texture auto|melody|melody_bass] [--out tab.json]` (default out: `<stem>.level<N>.tab.json` next to the input)
- `uv run tartal render tab.json [--alphatex x.alphatex] [--html x.html] [--title T]` (no flag → alphaTex on stdout)
- `uv run python scripts/arrange_timings.py` → `results/04-arranger-v1/timings.md` + tab/alphaTex/HTML for golden & S01–S03 in `data/results/04-arranger-v1/`
- `TARTAL_UPDATE_GOLDEN=1 uv run pytest tests/unit/render/test_alphatex.py -k golden` → regenerates `tests/golden/golden.level3.alphatex`
- `node scripts/check_alphatex.mjs <alphaTab-1.9.0/package/dist/alphaTab.mjs> file.alphatex...` → JSON per file, exit 1 on any diagnostic
- `uv run python scripts/span_table.py` → `results/03-hand-model/span_table.csv` · `uv run python scripts/fit_fitts.py moves.csv` (columns D_mm, W_mm, time_s) → Fitts a, b

## Interfaces in force
- `docs/plan/01-interfaces.md` v1.0, plus the stage-1 clarifications in §4: `event.slot` is **absolute** (from the first downbeat); `role ∈ {melody, bass, harmony, drone}`; `barre` = barre fret or null; one note per string per event; `midi == tuning[string-1] + capo + fret`; the melody is sorted and monophonic (1 ms tolerance); unknown keys are rejected.
- Example JSON for every contract: `tests/fixtures/schema/*.example.json` (round-trip tested).
- Lead sheets as produced (no contract change): `beats[0]` is always a downbeat (slot 0); `melody.source_by_section` ∈ {`vocals`, `basic_pitch:<stem>`}; `provenance.models` = step versions (demucs, beats, pitch, chroma, chords, bass, notes, tonic, sections, listen, tartal), used as the cache key of the lead sheet; `tonic.method = "krumhansl_chroma"`; `drone` empty and `ornament` null until day 6.

## Config and weights that matter
- `configs/guitars.yaml`: scale lengths (classical 650, acoustic 645, Gibson 628, Fender 648, 3/4 580).
- `configs/levels.yaml`: levels 1–5 (`max_fret` rel to capo 5/7/9/12/15, `max_fingers` 3/3/4/4/4, `barre` none/none/partial/full/full, texture, `subdiv_min`, `ornaments`, `bass_beats` [0]/[0,2]/all/all/all, weights `w` incl. `melody_octave` 1.5 and `missing_bass` 0.3/0.3/0.2/0.2/0.2). Levels 2/4 interpolated; stage 5 tunes. Loaded via `hand.levels.load_levels()` (pydantic, extra keys rejected).
- `configs/shapes/*.yaml`: open, barre_e, barre_a, triads, power. Movable shapes are written in open form (shift 0); `x` = muted; a test checks each spells its quality (fifth may be omitted).
- `pyproject.toml` `[tool.uv]`: TensorFlow overridden away (basic-pitch); torch from the cu124 index; chord-recognition pinned to codeberg `00825ad`; `setuptools<81` for resampy.

## Known gotchas (learned the hard way)
- basic-pitch 0.4.0 hard-requires TensorFlow on py3.11 → uv `override-dependencies`; import `ICASSP_2022_MODEL_PATH` (picks ONNX). Harmless CoreML/TFLite/TF warnings.
- resampy imports `pkg_resources` → keep `setuptools<81`.
- `chord_recognition.recognize()` decodes with **ffmpeg**; call `features.compute_cqt` + `model.load_ensemble/run_ensemble` + `decoder.decode_chords` on soundfile audio at 22050 Hz instead (see `scripts/smoke_models.py::run_chords`). It is slow (~1× real time, CPU CQT): cache it.
- `rmvpe.pt` (RVC distribution) = 128 mels, n_fft 1024, hop 160, fmin 30, fmax 8000, no TimbreFilter; the vendored code loads it `strict=True`.
- Beat This!: call `Audio2Beats(..., dbn=False)(signal, sr)` with our own audio; its file loader can fall back to madmom.
- Demucs: normalise by the mix's mean/std, `apply_model(..., segment=7.8, shifts=0, split=True)`; pass tensors, never `torchaudio.load`.
- On an instrumental the vocals stem is near-silent (RMS < 0.01). Solo piano lands in the `piano` stem, not `other`: the pipeline uses the loudest of other/piano/guitar, and for instrumentals the melody comes from Basic Pitch's skyline (RMVPE is a vocal model and tracks the accompaniment on piano).
- Bump a module's `VERSION` (or `pipeline.PIPELINE_VERSION` for assembly logic) whenever its output changes, or stale cache entries are reused.
- Keep torch/librosa imports inside functions: a cache hit must not import them (0.05 s vs ~2 s).
- Beat This! can misread meter (3/8 → 2 beats/bar); Krumhansl key can pick the dominant (S02 → E minor). The golden clip is 2/4 at 127.7 bpm.
- alphaTab is **1.9.0**, not 1.7: `\tempo` and `\ts` are bar metadata (first bar), dots are `3.2.4 {d}`, ties are fret `-` (`-.2.8`, also across bars and on open strings), the first track is implicit. API: `api.tex(text)`, `api.error.on(...)`, `playPause()`, `isLooping`, `playbackSpeed`. Soundfont `dist/soundfont/sonivox.sf2` (Apache-2.0), fonts `dist/font/`.
- `hand.costs.c_move` counts any change of lowest fret as a hand move; the arranger uses `arranger.frame_move` (4-fret frame, same Fitts formula) instead. Keep using `frame_move` for move costs/fast moves.
- Benchmark timings on this laptop jitter up to ~4× on identical work; take the best of several runs.

## Notes for the next stage (stage 5, levels / textures / capo)
- Textures today: `resolve_texture` returns the level texture; `candidates` only knows `melody` (no bass), `melody_open_bass` (open bass strings) and anything else = melody + bass. `arpeggio`/`fingerstyle` must add chord voicings: use `hand.shapes.voicings(...)` (melody-on-top, rule-valid) and memoise per (chord, melody, capo, level). The candidate cache key in `arrange()` is (melody, bass target, bass midi, chord pcs, root, beat_pos): extend it if candidates start to depend on more.
- `ArrangeOptions.texture` literals (`melody`, `melody_bass`, `arpeggio`, `fingerstyle`) differ from levels.yaml (`melody_open_bass` at level 1): align them in stage 5 (contract change → schema + fixtures + 01-interfaces).
- Capo: `options.capo == "auto"` → 0 now. A capo search can call `arrange` per capo 0–7 (each run 0.03–0.16 s per 30 s clip, ~1 s for 4 min) and compare `summary.total_cost`; `choose_melody_octave` already runs per capo.
- `subdiv_min` (level 1/2 = eighths) is not applied: 16th-note melodies are arranged as is.
- Melody octave: whole melody shifted once (warning "melody played an octave lower…"), then single notes ±12 as last resort (warning "N melody notes moved by a further octave"). S02 still needs 11 single shifts at levels 1/3 → capo/transposition search should reduce this.
- Bass is re-struck on every allowed beat while the chord lasts; textures should decide sustain vs re-strike.
- `summary.difficulty` / `chord_coverage` are placeholders for 7a. Event `cost` fields are weighted contributions (phys = w.phys·c_phys, move = w.move·frame move, music incl. extras).
- Level monotonicity test needs real difficulty numbers; today difficulty is not monotone across levels.
