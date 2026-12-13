# 00 · Brainstorm and overall plan

## 1. What we are really building (in one paragraph)

Three blocks with a JSON file between each pair. **Listen** turns audio into a *lead sheet* (beats, melody notes with ornaments, chords with confidence, bass, tonic, tala). **Arrange** turns the lead sheet plus a *hand profile* and a *level* into a *tab IR* by constrained search. **Show** renders the tab IR as alphaTex in alphaTab. Listen is slow (GPU, about 1 to 3 minutes a song) and runs once per audio file. Arrange is fast (under 2 seconds) and runs every time the user moves the level slider, changes the hand span or asks the agent for a change. That split drives the backend, the cache and the UX.

```
upload ─► ffmpeg ─► Demucs 6s ─► Beat This! ─► RMVPE(vocals) ─► chords ─► Basic Pitch(bass) ─► tonic/raga/gamak
                                                                                 │
                                                       leadsheet.json  (cached by sha256 of audio)
                                                                                 │
   hand profile + level + options ─► capo loop ─► candidates ─► hand rules ─► k-best Viterbi ─► LM re-rank
                                                                                 │
                                                                     tab IR (JSON) ─► alphaTex / MusicXML / GP
                                                                                 │
                                                       Next.js + alphaTab viewer, level slider, calibration, chat
```

## 2. Brainstorm: design choices and the one I recommend

| Question | Options | Recommendation and why |
|---|---|---|
| Unit of time for the search | every 16th slot / every beat / every onset | **Onset events on a 16th grid.** T = number of slots where something starts. Keeps T around 800 to 1500 for a 4-minute song and lets level 1 drop to 8th notes by merging events. |
| k-best over the whole song | list-Viterbi over all T / beam search / per-section | **Per-phrase k-best (8 bars), boundary state carried over.** Full-song list-Viterbi is O(T·K²·k) and gets slow with K=150, k=20. Per-phrase also matches the LM's 512-token context and the agent's `regenerate(section)` tool. |
| String numbering | 0 = low E / 1 = high E | **1 = high E … 6 = low E, everywhere**, because alphaTex uses it. One convention removes a whole class of bugs. |
| Frets with a capo | absolute / relative to capo | **Store relative to capo (what the player reads), compute millimetres on absolute frets** (`capo + fret`). Span on fret 2–6 with capo 3 is the span of absolute frets 5–9. |
| Chord confidence | model posterior / heuristic | The codeberg port returns spans only. **Compute confidence as chroma–template agreement** on the harmonic stems (other+piano+guitar+bass), mixed with label stability. Model-independent and good enough for drone switching. |
| Sections | MSAF / self-similarity / fixed blocks | **Fixed 8-bar phrases labelled P1, P2 …, plus a cheap repetition label** (chord-sequence match A, B …). Real structure analysis is out of scope for 15 days. |
| Queue | Celery / RQ / Arq | **RQ in Docker/WSL.** Simplest. RQ needs `fork`, so it does not run natively on Windows. That is fine because the worker runs in Linux. |
| Where to develop | native Windows / WSL2 | **WSL2 Ubuntu with CUDA** for Python, Redis and Docker. The repo can stay on `D:\` but clone into the WSL filesystem (`~/tartal`) for speed; `/mnt/d` is slow for pip and node_modules. |
| Python version | 3.10–3.12 | **3.11.** Basic Pitch and the audio stack are safest there. Pin it in `.python-version`. |
| Package manager | pip / conda / uv | **uv** for Python, **pnpm** for web. Fast, lock files. |
| Agent LLM | hosted / Ollama | **Provider adapter, two backends.** Ollama (Qwen-class 3–4B, 4-bit) for free local dev; hosted Claude through the Anthropic Python SDK for the demo. Default model ID `claude-opus-5-5`; switch to `claude-haiku-5-5` if you want cheaper. LLM only picks parameters, never writes notes. |
| Demo hosting | own laptop + tunnel / HF Spaces CPU / VPS | **Decide on day 9.** Cheapest reliable path: one Docker image (API + worker + Redis) on a CPU host, with Listen on CPU (about 3 to 6 minutes a song). Backup: run on your laptop and expose with a Cloudflare tunnel during demos. |

## 3. Ideas worth adding (cheap, high value)

- **Golden song**: one short royalty-free or self-recorded clip (30 s) whose lead sheet and tabs are committed. Every stage's tests run against it. Do this on day 1.
- **`tartal` CLI** from day 2: `tartal listen song.mp3`, `tartal arrange leadsheet.json --level 1 --span 100 --scale 648`, `tartal render tab.json --html out.html`. Every later stage, the benchmark and the backend reuse the same functions.
- **Static viewer page** (`tools/viewer/index.html`, alphaTab from a CDN) on day 4, so you see tabs long before the Next.js app exists.
- **Cost breakdown in the tab IR** (phys / music / move / lm per event). It powers `explain_shape(bar)`, the paper's figures and debugging.
- **Seeded, deterministic arranger**: same inputs give the same tab. Makes golden tests possible.
- **Name-that-tune audio rendering** with FluidSynth + a permissive soundfont from tab IR → MIDI, needed on day 12 anyway.

## 4. Ideas to park (do not build in 15 days)

End-to-end model training, strumming-pattern generation beyond simple tala patterns, Guitar Pro *import*, user accounts, a public tab library (also a legal no), YouTube links (legal no), mobile app, real-time playing feedback.

## 5. Repository layout (target by day 11)

```
TarTal/
├─ CLAUDE.md
├─ README.md
├─ LICENSE                     # MIT or Apache-2.0 for your code (decide day 1)
├─ THIRD_PARTY_NOTICES.md      # every model/library + licence, kept current
├─ pyproject.toml  uv.lock  .python-version  Makefile
├─ configs/
│  ├─ levels.yaml              # level presets: frets, fingers, barre, texture, weights
│  ├─ guitars.yaml             # scale lengths by guitar type
│  └─ shapes/                  # chord-shape library (YAML)
├─ src/tartal/
│  ├─ schema/      leadsheet.py  tab.py  profile.py        # pydantic models = 01-interfaces.md
│  ├─ listen/      audio.py separate.py beats.py melody.py notes.py chords.py bass.py
│  │               tonic.py sections.py pipeline.py cache.py
│  ├─ indian/      tonic.py drone.py raga.py gamak.py tala.py
│  ├─ hand/        geometry.py fingering.py rules.py costs.py fitts.py shapes.py
│  ├─ arrange/     events.py candidates.py viterbi.py kbest.py capo.py textures.py arranger.py
│  ├─ render/      alphatex.py midi.py musicxml.py gp.py
│  ├─ lm/          tokenizer.py dadagp.py model.py train.py export.py scorer.py
│  ├─ eval/        metrics.py difficulty.py baselines.py benchmark.py stats.py figures.py
│  ├─ api/         main.py jobs.py worker.py settings.py storage.py errors.py
│  ├─ agent/       tools.py llm.py agent.py
│  └─ cli.py
├─ tests/          unit/  golden/  fixtures/
├─ web/            Next.js app (pnpm)
├─ tools/viewer/   static alphaTab page for local checks
├─ notebooks/      01_models_smoke.ipynb, ...
├─ docker/         api.Dockerfile  worker.Dockerfile  compose.yaml
├─ kaggle/         train_tab_lm.ipynb, benchmark.ipynb
├─ paper/          LaTeX (ISMIR template), figures/
├─ results/        committed per-stage results: summaries, small CSVs, figures (see results/README.md)
├─ data/           (gitignored) songs/ cache/ dadagp/ saraga/ results/ (raw)
└─ docs/plan/      this package
```

## 6. Critical path and what can slip

```
D1 setup ─► D2 listen ─► D3 hand ─► D4 arranger ─► D5 levels+capo  ◄── MILESTONE (core)
                                          │
                     D6 indian ───────────┤
                     D7 metrics ──────────┼─► D8 baselines ─► D12 benchmark ─► D14 paper ─► D15 ship
                     D7 tab LM (Kaggle) ──┘ (optional: re-rank)
                     D9 backend ─► D10 frontend ─► D11 agent/deploy ◄── MILESTONE (demo)
                     D13 pilot study  (needs participants recruited by D8 and tabs by D11)
```

Core that must not slip: days 2–5, metrics on day 7, baselines on day 8, benchmark on day 12. Everything else has a cut option (see `02-risks-and-licences.md`).

## 7. Schedule changes I recommend (same 15 days)

1. **Start outside-world tasks on day 1, not when the stage arrives.** Email DadaGP, request Saraga access, ask a professor for arXiv endorsement (and co-authorship), and start recruiting 8–12 guitarists. Each of these has a wait you cannot code away.
2. **Send the pilot form on the evening of day 11, not day 12.** Collecting responses on day 13 alone will give you very few. The form only needs tabs and audio renders, which exist by day 8.
3. **Write the paper's method section on days 5–8 in 30-minute slots** (`paper/method.tex`). Day 14 then only has experiments, intro and related work.
4. **Treat the tab LM as optional from the start.** Decide on day 5: data in hand → train on day 7; otherwise ship physics-only and spend day 7 afternoon on metrics.
5. **Day 9–11 is the tightest block** (backend + frontend + agent + deploy). Keep the frontend to two pages and use the static viewer as a fallback.

## 8. Daily rhythm that fits Claude Code

- Morning: open the stage branch, plan mode, paste the kickoff prompt, review the plan (15 minutes).
- Build in small steps, `make test` after each.
- Evening: merge if green, kick off any long job (Kaggle training, benchmark run) overnight, append to the brief's decision log.
- One stage = one session. When a stage overruns, finish it the next morning in the same session name rather than mixing stages.
