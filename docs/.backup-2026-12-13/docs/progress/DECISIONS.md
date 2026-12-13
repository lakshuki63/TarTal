# TarTal — decision log

> Append-only. One line per decision, newest at the bottom. Decisions that change scope, design, licences or the paper. `/finish-task` adds the stage's decisions; add your own any time.

| Date | Stage | Decision | Why | Alternatives considered | Reversible? |
|---|---|---|---|---|---|
| 2026-12-10 | plan | Scope = 15-day version (search + small LM, not an end-to-end model) | Brief §11 | End-to-end Transformer | Yes |
| 2026-12-10 | plan | Working name TarTal (brief says FretFit); Python package `tartal` | Owner's choice | FretFit | Yes |
| 2026-12-10 | plan | Strings 1 = high E … 6 = low E; tab frets relative to capo, mm maths on absolute frets | Matches alphaTex; avoids capo bugs | 0-indexed low E | Costly after day 4 |
| 2026-12-10 | plan | Per-phrase (8-bar) k-best Viterbi with boundary carry-over | Speed; fits LM context and agent's section edits | Full-song list-Viterbi, beam search | Yes |
| 2026-12-10 | plan | Develop in WSL2; RQ worker in Linux/Docker | RQ needs fork; Redis/Docker simpler | Native Windows + Celery | Yes |
| 2026-12-10 | plan | `TARTAL_USE_LM=false` in production until DadaGP terms allow commercial use | Licence safety | Ship LM | Yes |
| 2026-12-10 | plan | Stage workflow: `/start-task` in a new session, `/finish-task` pushes, owner merges | Owner merges every stage | Claude merges | Yes |
| 2026-12-12 | 1 | Build stage 1 on native Windows; move to WSL2 Ubuntu before stage 9 | No WSL distro installed; avoid losing day 1; CI is Linux anyway | WSL first | Yes |
| 2026-12-12 | 1 | Use the 6 GB settings (Demucs default segment 7.8 s) | `nvidia-smi`: RTX 3050 6 GB; smoke peak 619 MB | 4 GB settings | Yes |
| 2026-12-12 | 1 | Code licence MIT | Plan default | Apache-2.0 | Yes |
| 2026-12-12 | 1 | torch/torchaudio 2.5.1+cu124 with demucs 4.0.1 (spec pin) | Works with Demucs via soundfile tensors; demucs 4.1.0 (Jul 2026) exists but unneeded | demucs 4.1.0 + newer torch | Yes |
| 2026-12-12 | 1 | Drop TensorFlow from basic-pitch with a uv override; ONNX backend + `setuptools<81` | Keeps TF out of the image; resampy needs pkg_resources | Install TF | Yes |
| 2026-12-12 | 1 | Core deps vs `models` extra; CI installs core + dev only | Fast CPU CI, no weights | One dependency set | Yes |
| 2026-12-12 | 1 | Tab IR `event.slot` is absolute; `role` enum melody/bass/harmony/drone | Conventions define slots from the first downbeat; clarified in 01-interfaces §4 | Slot within bar | Costly after day 4 |
| 2026-12-12 | 1 | Planning docs, progress notes, CLAUDE.md, .claude/ and tools/ are local-only (gitignored); backed up to ../TarTal_private_backup via tools/local-docs.sh | Owner wants the plan and Claude files off GitHub | Keep public | Yes (still in old commits on GitHub) |
| 2026-12-12 | 2 | Stage 2 branch made from main with `chore/setup` merged in (its 3 untracking commits were never merged to main) | Keeps planning docs/Claude files off GitHub; avoids a separate PR | Owner merges chore/setup first | Yes |
| 2026-12-12 | 2 | Instrumentals (vocal stem RMS < 0.01): the melody comes from Basic Pitch's skyline on the loudest of other/piano/guitar, not RMVPE | RMVPE is a vocal model; on S02 it tracked the piano's left hand; Basic Pitch got the melody right | RMVPE on 'other' (spec) | Yes |
| 2026-12-12 | 2 | Skyline melody: skip onsets > a fifth under a still-sounding note; drop notes > an octave from both neighbours | Removes left-hand/harmonic intrusions while keeping legato steps down (golden 45/45) | Top note per onset (spec) | Yes |
| 2026-12-12 | 2 | Grid origin = first downbeat (whole bars counted back); the remaining pickup is dropped with a warning | Slot type is "from the first downbeat"; slots must be ≥ 0 | Synthetic pickup bar | Costly after day 4 |
| 2026-12-12 | 2 | Cache raw RMVPE cents + salience; apply the voicing threshold after the cache | Day 6 tunes the threshold and gamak from the raw track without rerunning the model | Cache thresholded f0 | Yes |
| 2026-12-12 | 2 | Model calls go through a `Backend` protocol; tests use a fake | CPU CI covers the full pipeline (cache, fallback, progress) without weights | monkeypatch | Yes |
| 2026-12-12 | 2 | Stage 2 marked done with the golden clip open (golden from the synthetic song) | Owner's choice; stage 3 doesn't depend on it | wip | Yes |
| 2026-12-12 | 3 | Barre only when needed: > 4 fretted notes and ≥ 2 on the lowest fret with no lower played string between; otherwise one finger per note | Spec rule made open A, Em, E5 barres, failing level 1 | Spec rule (any 2 notes on the lowest fret) | Yes |
| 2026-12-12 | 3 | `rules.check(..., melody=None)` takes the melody note; `c_move(prev_pos_abs, cur_notes, dt_since_last_fretted, ...)` | Notes carry no role; open-string events must give free move time, so the arranger tracks position + time in its state | Notes with roles; prev as notes | Yes |
| 2026-12-12 | 3 | `c_phys`/`c_move` unweighted at the top; arranger total = w.phys·c_phys + w.move·c_move + c_music (+ w.lm·c_lm); c_music applies melody/chord/bass weights | One place for weighting; documented in levels.yaml | Weight inside each cost | Yes |
| 2026-12-12 | 3 | levels.yaml: all 5 levels, 2 and 4 interpolated (L2 max_fret 7/3 fingers/no barre; L4 max_fret 12/full barre) | Brief gives 1/3/5; stage 5 tunes | Only 1/3/5 | Yes |
| 2026-12-12 | 3 | Fitts defaults a = 0.10 s, b = 0.12 s/bit kept; `scripts/fit_fitts.py` built for later fitting | Spec allows defaults if stated in the paper | Fit now (no data) | Yes |
| 2026-12-12 | 3 | Voicings with a melody: drop shape notes ≥ melody, place the melody on any string (replacing that string's note); melody may be a non-chord tone; fifth optional, root required | Gives melody-on-top voicings from a small shape library | Only add melody on a higher unused string (spec) — found none for many melodies | Yes |
| 2026-12-12 | 4 | Pin alphaTab 1.9.0 (CDN `@coderline/alphatab@1.9.0`), not 1.7 | Latest release on day 4; syntax verified in its docs and with its own AlphaTexImporter | 1.7.x | Yes |
| 2026-12-12 | 4 | Viewer template at `src/tartal/render/viewer.html` (package data) instead of `tools/viewer/index.html` | `tools/` is gitignored (local-only); one template serves `--html` and the standalone `?file=`/paste page | Separate standalone file | Yes |
| 2026-12-12 | 4 | Automate the "loads in alphaTab" check now with `scripts/check_alphatex.mjs` (Node + npm package, nothing committed) | Catches syntax errors in CI-able form before day 9 Playwright | Manual browser check only | Yes |
| 2026-12-12 | 4 | Arranger move cost uses a 4-fret hand frame (`frame_move`): free inside the frame, minimal shift otherwise, same Fitts formula as `c_move` | `c_move` counted every lowest-fret change as a move (22 fast moves on golden L1 → 1) | Use `c_move` as is | Yes |
| 2026-12-12 | 4 | Shift the whole melody by one octave (0/−12/+12, fewest out-of-range notes, 0 on ties) before per-note ±12 fallback | Per-note shifts flipped octaves note by note (57/81 golden notes at L1), melody unrecognisable | Per-note only (spec) | Yes |
| 2026-12-12 | 4 | Bass notes only on strings 4–6, below the melody; level 1 texture `melody_open_bass` = open bass strings only | A "bass" landed on string 2 | Any lower string (spec) | Yes |
| 2026-12-12 | 4 | Bass beat positions per level in `levels.yaml` (`bass_beats`: L1 [0], L2 [0,2], L3–5 all); weights `melody_octave` 1.5, `missing_bass` 0.3/0.2 | Level behaviour belongs in config (CLAUDE.md); spec's beat rule | Code branches | Yes |
| 2026-12-12 | 4 | Viterbi state approximation: open-only/empty candidates inherit (frame, last fretted time) from their best predecessor via back-pointers | Exact state (candidate × frame × time) multiplies K; generic Viterbi stays exact and brute-force tested | Expanded exact state | Yes |
| 2026-12-12 | 4 | Placeholder summary metrics: difficulty = mean max(0, w.phys·c_phys + w.move·move); chord_coverage = mean chord-tone coverage (0 if no chords) | Real metrics arrive in 7a | — | Yes |
