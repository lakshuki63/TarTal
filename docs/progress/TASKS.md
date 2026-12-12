# TarTal task tracker

Status of every stage. `/finish-task` ticks the items that were checked and sets the stage to **done** (or **wip** if pushed unfinished); `/start-task` and `/status` read it. Keep it honest: tick only what was checked.

Legend: `[ ]` not started · `[~]` partly / waiting on you · `[x]` done · `[-]` cut (say why in DECISIONS.md)

## Overview

| Stage | Branch | Status | Started | Finished | PR | Results |
|---|---|---|---|---|---|---|
| 1 | `chore/setup` | wip (waiting on you: songs, golden clip, emails) | 2026-12-10 | | not opened yet | `results/01-setup/` |
| 2 | `feat/listen-pipeline` | not started | | | | `results/02-listen-pipeline/` |
| 3 | `feat/hand-model` | not started | | | | `results/03-hand-model/` |
| 4 | `feat/arranger-v1` | not started | | | | `results/04-arranger-v1/` |
| 5 | `feat/levels-capo` | not started | | | | `results/05-levels-capo/` |
| 6 | `feat/indian-music` | not started | | | | `results/06-indian-music/` |
| 7a | `feat/eval-metrics` | not started | | | | `results/07a-eval-metrics/` |
| 7b | `feat/tab-lm` | not started | | | | `results/07b-tab-lm/` |
| 8 | `feat/rerank-baselines` | not started | | | | `results/08-rerank-baselines/` |
| 9 | `feat/backend-api` | not started | | | | `results/09-backend/` |
| 10 | `feat/frontend` | not started | | | | `results/10-frontend/` |
| 11a | `feat/agent` | not started | | | | `results/11a-agent/` |
| 11b | `chore/deploy` | not started | | | | `results/11b-deploy/` |
| 12 | `exp/benchmark` | not started | | | | `results/12-benchmark/` |
| 13 | `exp/pilot-study` | not started | | | | `results/13-pilot-study/` |
| 14 | `docs/paper` | not started | | | | `results/14-paper/` |
| 15 | `release/v0.1` | not started | | | | `results/15-ship/` |

## Outside-world tasks (you, not Claude)

- [ ] Email DadaGP authors (access + commercial-use question) — day 1
- [ ] Request Saraga access — day 1
- [ ] Ask a professor for arXiv endorsement / adviser credit — day 1
- [ ] Ask college about ethics for the pilot study — day 1
- [ ] Recruit 8–12 guitarists — start day 1, confirm by day 8
- [ ] Collect 20 test songs (audio you own) — by day 6
- [ ] Measure your own hand span (frets 1+4 / 1+5 / 2+6) — day 5
- [ ] Send pilot form — day 11 evening
- [ ] Choose demo host — day 9

## Stage 1 · Day 1 · Setup and data requests

Branch `chore/setup` · session `claude -n setup`

- [~] `nvidia-smi` works in WSL; VRAM recorded. — VRAM recorded (6 GB) on native Windows; no WSL Ubuntu yet (decision: build natively, WSL before stage 9).
- [~] `make test` green locally and in CI. — green locally (44 passed); CI runs on first push.
- [~] Smoke script runs all 5 models on 3 songs; timings and VRAM pasted into `results/01-setup/smoke.md`. — all 5 models run, on the synthetic clip only (no songs yet).
- [ ] Golden clip committed; manifest has 20 songs (or a list of what is missing). — needs you.
- [ ] Four emails sent and recruitment post out. — needs you.

## Stage 2 · Day 2 · Listen pipeline

Branch `feat/listen-pipeline` · session `claude -n listen`

- [ ] `tartal listen tests/fixtures/golden.wav` writes a valid lead sheet (schema validation passes).
- [ ] Second run is a cache hit and takes < 2 s.
- [ ] Unit tests: slot quantisation with tempo drift; chord-span merging; note segmentation on a synthetic f0 (sine sweep + steps); sha stability.
- [ ] Runs on 3 real songs; per-step timings noted in `results/02-listen-pipeline/timings.md`.
- [ ] Golden lead sheet committed as `tests/golden/golden.leadsheet.json`; golden test compares with tolerances (melody notes ±1 slot, same pitches).

## Stage 3 · Day 3 · Hand model

Branch `feat/hand-model` · session `claude -n hand-model`

- [ ] `span_mm([1,5], 650) ≈ 126.6`, `span_mm([12,16], 650) ≈ 67.0`, `span_mm([1,5], 600) ≈ 116.8` (±0.1).
- [ ] F major full barre (`1 1 2 3 3 1`, strings 1→6) fails level 1 (barre) and passes level 4 for a 100 mm hand.
- [ ] Open C (`0 1 0 2 3 x`) passes level 1 with 3 fingers, no barre.
- [ ] Same fret-pattern shape fails at frets 1–5 and passes at 12–16 for an 80 mm hand (the core mm-vs-frets claim).
- [ ] Capo test: frets rel 2–6 with capo 3 measured on abs 5–9.
- [ ] Fitts: zero cost for zero move; cost grows with D and as dt shrinks; open-string event lets the hand move for free.
- [ ] Property test (hypothesis): span is non-negative, monotone in fret distance, shrinks up the neck.
- [ ] Coverage of `hand/` ≥ 90 %.

## Stage 4 · Day 4 · Arranger v1 (melody + bass) and alphaTex

Branch `feat/arranger-v1` · session `claude -n arranger-v1`

- [ ] Viterbi unit test on a 3-step toy problem with known optimum; brute-force check on random small problems (T ≤ 6, K ≤ 5).
- [ ] Every note in the output passes `hand.rules.check`.
- [ ] Melody is the highest pitch in every event that has a melody note.
- [ ] Deterministic: same inputs → identical JSON.
- [ ] alphaTex golden test: `tests/golden/golden.level3.alphatex` matches; the file loads in alphaTab without errors (manual check today; automated Playwright check on day 9).
- [ ] A real song's tab plays back in the viewer and the melody is recognisable to you.
- [ ] Arrange time for a 4-minute song < 2 s on the laptop CPU.

## Stage 5 · Day 5 · Levels, textures and capo search — MILESTONE: playable level-1 tab

Branch `feat/levels-capo` · session `claude -n levels-capo`

- [ ] Level monotonicity on the golden song and 3 real songs: difficulty(L1) < L2 < L3 < L4 < L5 (or ≤ with a written reason).
- [ ] Level-1 output never uses a barre, never exceeds fret 5 (rel), melody only on strings 1–3.
- [ ] Capo search returns a capo in 0–7, and with `capo=0` forced the cost is ≥ the auto result.
- [ ] Smaller `max_span_mm` never increases the number of shapes over that span (sanity).
- [ ] **You played a level-1 tab of a real song end to end.** Note the song id in the brief's decision log.

## Stage 6 · Day 6 · Indian-music features

Branch `feat/indian-music` · session `claude -n indian`

- [ ] Synthetic f0 tests: steady note → 1 note; glide C→D in 200 ms → slide; 6 Hz ±60 cents wobble → vibrato; Sa recovered within 20 cents on a synthetic drone + melody.
- [ ] Sa-capo picks capo 2 for Sa = F# (E string + 2), capo 0 for Sa = D or A.
- [ ] Drone regions appear on a bhajan/classical track and not on a Western pop track.
- [ ] Glides in the tab are on one string (metric "% glides as slides" works on the golden data).
- [ ] 5 Indian songs arranged at levels 1 and 3; notes on each in `results/06-indian-music/listening-notes.md` (what sounds right, what does not).
- [ ] Sa error on the 2 Saraga tracks recorded.

## Stage 7a · Day 7 · Evaluation metrics

Branch `feat/eval-metrics` · session `claude -n eval-metrics`

- [ ] Unit tests with hand-built tiny tabs where the answers are known by hand.
- [ ] `tartal eval` runs on the 5 songs × levels 1/3/5 you already have.

## Stage 7b · Day 7 · Tab language model

Branch `feat/tab-lm` · session `claude -n tab-lm`

- [ ] Training started (loss falling) before you sleep.
- [ ] Tokeniser and model shape tests pass in CI on CPU with a tiny config.

## Stage 8 · Day 8 · k-best + LM re-ranking, and baselines 1–3

Branch `feat/rerank-baselines` · session `claude -n rerank-baselines`

- [ ] k-best: the first path equals plain Viterbi; costs non-decreasing; brute-force check on toy problems for k = 5.
- [ ] Re-rank never returns a tab that fails hand rules (all k paths are rule-valid).
- [ ] All 4 systems run on the golden song and 3 real songs, and `tartal eval` gives numbers for each.
- [ ] Arrange with k = 20 and LM on CPU (ONNX) < 5 s for a 4-minute song.
- [ ] Method section draft (`paper/method.tex`) has the cost function and k-best + re-rank paragraph.

## Stage 9 · Day 9 · Backend API, queue, caching, limits, Docker

Branch `feat/backend-api` · session `claude -n backend`

- [ ] `docker compose up` → upload golden clip with curl → poll status → get tab → audio files gone from disk.
- [ ] Tests: 413 for > 20 MB, 422 for non-audio, `AUDIO_TOO_LONG` for > 6 min, 403 with wrong owner token, cache hit on re-upload, timeout produces `TIMEOUT`.
- [ ] CI runs unit + API tests (with Listen mocked) and builds the image.
- [ ] Licence guard test passes.

## Stage 10 · Day 10 · Frontend

Branch `feat/frontend` · session `claude -n frontend`

- [ ] Upload golden clip → progress → viewer shows tab and plays it.
- [ ] Moving the slider from 1 to 5 visibly changes the tab within ~1 s.
- [ ] Changing span from 120 to 80 mm changes shapes on a song with stretches.
- [ ] `geometry.ts` test matches Python for the brief's 3 reference values.
- [ ] Playwright smoke test (upload → viewer) passes locally.

## Stage 11a · Day 11 · Agent

Branch `feat/agent` · session `claude -n agent`

- [ ] Fake-LLM tests: "easier chorus" → `regenerate(sections=[chorus ids], level=current−1)`; "no capo" → `capo=0`; "why is bar 12 hard" → `explain_shape(12)`.
- [ ] Live test with the hosted model on 5 phrasings each; log success rate in `results/11a-agent/agent-eval.md`.
- [ ] Out-of-range requests ("level 9") are clamped and explained.

## Stage 11b · Day 11 · Deploy

Branch `chore/deploy` · session `claude -n deploy`

- [ ] Live URL works end to end from your phone.
- [ ] Audio deleted on the server after processing (check the volume).
- [ ] README merged.

## Stage 12 · Day 12 · Benchmark run and ablations

Branch `exp/benchmark` · session `claude -n benchmark`

- [ ] One command `tartal bench configs/benchmark.yaml` reproduces all tables from cached lead sheets.
- [ ] Main table, ablation table and 3 figures exist in `paper/`.
- [ ] Results summarised in `results/12-benchmark/summary.md` with honest notes on failures (pick 1–2 bad examples for the discussion section).
- [ ] Resume bullet blanks can now be filled with real numbers (e.g. % unplayable shapes vs naive baseline).

## Stage 13 · Day 13 · Pilot study analysis

Branch `exp/pilot-study` · session `claude -n pilot`

- [ ] Stats script reproduces all numbers from the CSV.
- [ ] 2–3 figures in `paper/figures/`.
- [ ] Limitations paragraph written (small N, convenience sample, songs chosen by the author).

## Stage 14 · Day 14 · Paper writing

Branch `docs/paper` · session `claude -n paper`

- [ ] PDF builds with `make paper`, within 6 pages + references.
- [ ] All numbers come from generated tables.
- [ ] Honest statement of overlap with Song2Guitar.

## Stage 15 · Day 15 · Ship — MILESTONE: arXiv preprint

Branch `release/v0.1` · session `claude -n ship`

- [ ] arXiv submission ID received.
- [ ] `v0.1.0` release published; demo URL works.
- [ ] Video recorded; resume updated.
