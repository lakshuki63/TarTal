# FretFit — Project Brief

Context file for every chat in this project. Last updated: 10 Dec 2026.

## 1. What we are building

**FretFit** turns any song (Hindi, Tamil, Telugu, Punjabi film songs, bhajans, Carnatic/Hindustani, English pop) into guitar tabs that a specific player can actually play: fitted to their hand span, their guitar's scale length, and their skill level (1–5).

Goals, in priority order:
1. A working, production-quality web app (demo-ready).
2. A research paper: arXiv preprint at day 15, extended later for ISMIR 2027 (London, 12–16 Sep 2027; deadline not yet announced, recent years fell mid-April to late May).
3. A strong resume entry.

## 2. Owner and constraints

- 3rd-year student, proficient in ML/DL, GenAI and agentic AI.
- **Timeline: 15 days**, full-time.
- **Hardware:** laptop RTX 3050 (4 GB VRAM on most laptops, 6 GB on the 2023 refresh; check with `nvidia-smi`). Free backup GPU: Kaggle (about 30 GPU h/week, P100 or 2×T4, 12 h sessions).
- **Coding tool:** Claude Code in the terminal, one git branch and one session per stage.
- Must work well on **Indian songs**.

## 3. Novelty (what the paper claims)

Prior work:
- **Song2Guitar** (Ariga, Fukayama, Goto, ISMIR 2017): HMM/Viterbi guitar arrangement from audio, 3 coarse difficulty levels, tested with 1 guitarist; its EASY level was played as harder than NORMAL.
- **Pop2Guitar / MultiCover** (arXiv 2612.13366, 8 Dec 2026): T5 model producing guitar MIDI from pop audio. No tablature, no playability, no difficulty control.
- **Commercial tools** (Songsterr AI, Klangio, Songscription, Chordify, Tabtify): transcribe existing guitar, give chords only, or map piano notes onto a guitar neck.

FretFit's contributions:
1. **Physics-based hand model**: reach measured in millimetres from fret geometry, personalised to the player's measured hand span and guitar scale length.
2. **Difficulty-controllable arranger**: constrained Viterbi search, re-ranked by a small learned tab language model.
3. **Indian-music support**: Sa-aligned capo, drone mode, raga-aware voicings, gamak mapped to slides and vibrato, tala-aware rhythm.
4. **Evaluation**: 20 songs (10 Indian, 10 Western), 4 systems, ablations, pilot user study.

Be honest in the paper: Song2Guitar also used Viterbi. The differences are contributions 1–4.

## 4. Architecture

```
Audio upload
  → LISTEN (pretrained models): stems, beats, vocal pitch, chords, bass, tonic/key
  → lead sheet JSON (per beat: melody notes + ornaments, chord + confidence, bass, section)
  → ARRANGE (our code): capo search → candidate shapes → hand-model filter
      → k-best Viterbi → re-rank with tab LM
  → tab (alphaTex; Guitar Pro / MusicXML export)
  → SHOW (web): alphaTab viewer + playback, level slider, hand calibration, chat agent
```

### Models and tools (licences must allow commercial use in production)

| Step | Tool | Licence |
|---|---|---|
| Stem separation | Demucs `htdemucs_6s` | MIT |
| Beats / downbeats | Beat This! (CPJKU, ISMIR 2024, ~20M params) | MIT (code + weights) |
| Vocal pitch | RMVPE (Interspeech 2023, 90.5M params) | MIT on HF mirror `mirbox/RMVPE`; confirm upstream |
| Chords | Large-vocabulary chord recognition port (codeberg `zopieux/chord_recognition`, CNN-LSTM + HMM) | MIT |
| Bass notes | Spotify Basic Pitch on bass stem | Apache-2.0 |
| Tab rendering | alphaTab (browser) | MPL-2.0 |
| Backend | FastAPI + Redis + worker queue (RQ/Celery/Arq), Docker | Open source |
| Frontend | Next.js + alphaTab | — |

**Never in the production image:** madmom pretrained models (CC BY-NC-SA), MuScriptor weights (CC BY-NC), Saraga audio (CC BY-NC-SA). These are research-only.

## 5. Hand model and search (core logic)

- Fret position: `d(n) = L · (1 − 2^(−n/12))`, where L is the scale length in mm. Span of a shape = `d(f_max) − d(f_min)`.
  - On L = 650 mm: frets 1→5 span 126.6 mm; frets 12→16 span 67.0 mm.
  - On L = 600 mm: frets 1→5 span 116.8 mm.
- **Hard rules:** span ≤ the user's max span; ≤ 4 fretting fingers (a barre counts as 1); ≤ 1 note per string; the melody is the highest sounding note.
- **Soft costs:**
  - stretch (as a fraction of max span);
  - number of fingers and barres;
  - hand move in mm against the time the tempo allows (Fitts's law: `MT = a + b·log2(1 + D/W)`);
  - position up the neck;
  - open-string bonus;
  - melody missing or octave-shifted;
  - missing chord tones or bass;
  - −log P under the tab LM.
- **Total cost:** `C = Σ_t [ w_p·C_phys + w_m·C_music + w_h·C_move − w_ℓ·log P_LM ]`.
- **Search:** candidates per beat (melody at every string/fret × voicings from a shape library), filter by rules, Viterbi in O(T·K²), k-best (about 20) paths re-ranked by the LM, repeated for capo 0–7.

### Difficulty levels

| Level | Frets | Fingers / barre | Texture |
|---|---|---|---|
| 1 | 0–5 | ≤3, no barre | Melody on top 3 strings + open-string bass on beat 1 |
| 2 | 0–7 | ≤3, no barre | Melody + bass on beats 1 and 3 |
| 3 | 0–9 | ≤4, partial barre | Melody + simple arpeggio |
| 4 | 0–12 | ≤4, barre | Fingerstyle, alternating bass |
| 5 | 0–15 | any | Full fingerstyle, fills, techniques |

## 6. Indian-music handling

| Feature | Fix |
|---|---|
| Tonic (Sa) | Estimate from the melody pitch histogram plus drone detection (published methods average ~90%). Choose a capo so Sa lands on an open string (E/A/D) |
| No chords (classical, devotional, drone) | Low chord confidence → drone mode: melody + open-string Sa/Pa bass |
| Raga scale (komal/tivra) | Allowed pitch classes from the melody; reject voicings outside them |
| Gamak / meend / andolan | Segment the pitch curve: steady → note; glide → slide on the same string; oscillation → vibrato/bend. Drop at levels 1–2 |
| Shruti / microtones | Round to the nearest semitone; mark bends at level 5 |
| Tala (dadra 6, rupak 7, keherwa 8, teentaal 16) | User confirms the tala; group beats into cycles; tala-specific patterns |
| Instrumental interludes | Vocal stem silent → melody from the "other" stem via Basic Pitch |

Test songs: 4 Hindi film (ballad, dance, old classic, recent hit), 2 South Indian film, 1 Punjabi, 1 bhajan, 2 Saraga tracks (have tonic/melody/tala annotations; research only). Never publish copyrighted audio or full tabs; report metrics only.

## 7. ML / GenAI components

- **Tab language model (trained by us):** decoder-only Transformer, 6 layers, width 384, 6 heads (~11M params), 512-token context, DadaGP-style tokens (bar, position, `string:fret`, duration). Trained on DadaGP guitar tracks with fp16 and transposition augmentation, on Kaggle or overnight on the 3050. Exported to ONNX.
  - Data access: email the DadaGP authors on day 1.
  - Fallback by day 5: SynthTab annotations, or ship physics-only and call the LM future work.
- **Optional difficulty predictor:** LightGBM on hand-model features, trained on pilot-study ratings.
- **Arrangement agent:** LLM with tool calling (hosted, or a local 3–4B model via Ollama).
  - Tools: `regenerate(section, level, texture, capo)`, `explain_shape(bar)`, `practice_plan(days)`.
  - The LLM never writes tab notes itself; the arranger guarantees playability.

## 8. Evaluation

- **Systems:**
  1. Chords only.
  2. Naive transcribe-then-tab (Basic Pitch on the full mix, top notes, lowest fret).
  3. FretFit without the hand model (limits in frets instead of mm).
  4. FretFit full.
- **Automatic metrics:**
  - melody accuracy (top voice vs RMVPE melody, mir_eval, octave-tolerant);
  - chord coverage;
  - % of shapes within reach for 3 hand profiles (placeholder spans 80/100/120 mm, to be replaced with measured values);
  - max stretch and fast moves;
  - difficulty monotonicity across levels;
  - Sa error in cents on the Saraga tracks;
  - % of glides written as slides.
- **Pilot study:** 8–12 guitarists, playability ratings and blind level ranking; name-that-tune test with 10 listeners; Wilcoxon signed-rank tests; labelled as a pilot.
- **Ablations:** mm vs frets; with and without the LM; Indian handling on/off; capo search on/off.

## 9. 15-day plan and workflow

| Day | Stage | Git branch | Done when |
|---|---|---|---|
| 1 | Setup + data requests | `chore/setup` | Repo, env, CUDA OK; DadaGP emailed; 20 songs collected; all models run on 3 songs |
| 2 | Listen pipeline | `feat/listen-pipeline` | One function writes lead-sheet JSON; cached by audio hash |
| 3 | Hand model | `feat/hand-model` | mm maths, shape library, rules, Fitts cost; unit tests pass |
| 4 | Arranger v1 | `feat/arranger-v1` | Viterbi melody + bass → alphaTex visible in alphaTab |
| 5 | Levels + capo | `feat/levels-capo` | **Milestone: playable level-1 tab of a real song** |
| 6 | Indian features | `feat/indian-music` | Sa/capo, drone, raga filter, gamak, tala; tested on 5 songs |
| 7 | Tab LM data + metrics | `feat/tab-lm`, `feat/eval-metrics` | Training started; 6 metric scripts work |
| 8 | Re-ranking + baselines | `feat/rerank-baselines` | k-best + LM re-rank; baselines 1–3 |
| 9 | Backend | `feat/backend-api` | FastAPI, queue, caching, limits, Dockerfiles |
| 10 | Frontend | `feat/frontend` | Upload/progress, viewer, slider, calibration |
| 11 | Agent + deploy | `feat/agent`, `chore/deploy` | **Milestone: demo site live** |
| 12 | Benchmark run | `exp/benchmark` | 20 songs × 3 levels × 4 systems; ablations |
| 13 | Pilot study | `exp/pilot-study` | Ratings collected; stats; figures |
| 14 | Paper writing | `docs/paper` | Method, experiments, intro, related work drafted |
| 15 | Ship | `release/v0.1` | **Milestone: arXiv preprint**; GitHub release, demo video, resume |

**Workflow rules:**
- One branch per stage, one named Claude Code session per stage (`claude -n <stage>`).
- Start each stage in plan mode, review the plan, then build.
- Merge to `main` only when tests pass.
- Use `/clear` between unrelated tasks.
- The repo's `CLAUDE.md` stays short: commands, conventions, gotchas.

**Cut order if behind schedule:** agent → tab LM → Guitar Pro export → levels 2 and 4.

**Production checklist:**
- Upload limits: audio only, ≤20 MB, ≤6 min.
- Queue with progress and a per-job timeout.
- Cache by audio hash.
- Delete audio after processing.
- Unit and golden tests; CI.
- Structured logs and user-readable errors.
- Commercial-licence weights only.

## 10. Legal guardrails

- Tabs are shown only to the uploader; no public library of copyrighted songs.
- No YouTube downloading; file upload only.
- DadaGP is for research; confirm before training a commercial model on it.
- Not legal advice: check with the college or a lawyer before a public launch.

## 11. Decision log (append as we go)

- 10 Dec 2026: Scope set to the 15-day version (search + small LM, not an end-to-end model).
- 10 Dec 2026: Working name FretFit; target arXiv at day 15, ISMIR 2027 later.

## 12. Open questions

- RTX 3050: 4 GB or 6 GB?
- DadaGP access granted?
- Hosting choice for the demo.
- Final list of the 20 test songs.

## 13. Related docs (in this chat history)

- *Any Song to Guitar: Research Plan* — full literature review and references.
- *15-Day Build Guide* — plain-language explanation of every part.
