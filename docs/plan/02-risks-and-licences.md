# 02 · Risks, licences and decision points

Not legal advice. Check with your college or a lawyer before a public launch.

## 1. Licence register

"Prod" means it may go into the production Docker image. Re-check each row when you install it and record the exact version and licence text in `THIRD_PARTY_NOTICES.md`.

| Component | Use | Licence (as checked 10 Dec 2026) | Prod? | Notes / action |
|---|---|---|---|---|
| Demucs `htdemucs_6s` | stems | MIT (code + weights) | Yes | Upstream repo is no longer actively maintained; pin `demucs==4.0.1` and a torch/torchaudio pair it works with (newer torchaudio moved audio I/O to torchcodec; load audio with soundfile and pass tensors). Guitar/piano stems of the 6-source model are weak; we only rely on vocals, bass and "other". |
| Beat This! (CPJKU) | beats/downbeats | MIT, code and weights | Yes | Use `dbn=False`. `dbn=True` pulls in madmom, which is the thing we must keep out of prod. README warns some training data is copyrighted; weights are MIT. |
| RMVPE | vocal pitch | Upstream code `Dream-High/RMVPE`: **Apache-2.0**. HF mirror `mirbox/RMVPE`: states MIT | Yes, with notice | Apache-2.0 allows commercial use; keep its LICENSE/NOTICE in `THIRD_PARTY_NOTICES.md`. Record which weight file you use and where it came from (the common `rmvpe.pt` comes via the RVC project). Brief said "confirm upstream": done, it is Apache-2.0, which is fine. |
| Chord recognition (codeberg `zopieux/chord_recognition`) | chords | Port says the original ISMIR 2019 project is MIT | Likely yes | The port's README does not state the weights' licence. Check the original ISMIR2019 repo's LICENSE covers the bundled weights before prod. Output has no confidence field, so we compute our own (see 01-interfaces). |
| Basic Pitch (Spotify) | bass notes, "other" stem melody, naive baseline | Apache-2.0 | Yes | Use the ONNX backend to avoid TensorFlow in the image. |
| ffmpeg | decode/trim | LGPL/GPL depending on build | Yes, as a separate binary | Call it as a subprocess from the distro package; do not link it. |
| alphaTab | viewer + playback | MPL-2.0 | Yes | Unmodified use from npm is fine. If you edit alphaTab's own files, publish those files. Its default soundfont has its own licence: check it before prod. |
| FluidSynth + soundfont | audio renders for study | FluidSynth LGPL; pick a permissive soundfont (e.g. MIT-licensed FluidR3_GM) | Research only needed | Only used offline for the study. |
| DadaGP | tab LM training | Access by request; research dataset of Guitar Pro files scraped from the web; licence terms are whatever the authors send you | **No, until confirmed** | Ask in your day-1 email whether a model trained on it may be used in a commercial product. Until a clear yes, set `TARTAL_USE_LM=false` in the prod image and use the LM for research results only. |
| SynthTab | LM fallback data | Check terms on download | Research | Derived from DadaGP, so the same question applies. |
| madmom pretrained models | none in prod | CC BY-NC-SA | **No** | Research notebooks only. CI check fails the build if `madmom` is importable in the prod image. |
| MuScriptor weights | none in prod | CC BY-NC | **No** | Same rule. |
| Saraga audio + annotations | tonic/tala checks | CC BY-NC-SA, access by request | **No** | Research only; never in the image or repo; report metrics only. |
| Your test songs | evaluation | Copyrighted | **No** | Use audio you own. No YouTube downloads. Never commit audio or full tabs. Report metrics only. |
| Hosted LLM (agent) | intent → tool call | Provider terms | Yes | Send only the user's message and tab parameters, never audio. |
| Ollama + small model | local agent dev | Check the chosen model's licence (many are Apache-2.0; some have custom terms) | Depends | Record it in notices if shipped. |

**CI guard (day 9):** a test that imports the prod dependency set and fails if `madmom`, MuScriptor or any file under `data/saraga` is present, and that `THIRD_PARTY_NOTICES.md` lists every package in `uv.lock` marked prod.

## 2. Hardware limits (RTX 3050 laptop)

Run `nvidia-smi` on day 1 and write the VRAM in the brief.

| Job | 4 GB plan | 6 GB plan |
|---|---|---|
| Demucs 6s | `segment` small (e.g. 7–8 s), `--shifts 0`, fp32; or CPU if OOM | default segment |
| RMVPE (90.5M) | fine on GPU; process in 30 s chunks | fine |
| Beat This! (~20M) | fine | fine |
| All models together | **No.** Load, run, `del`, `torch.cuda.empty_cache()` per step | Still one at a time |
| Tab LM training (~11M) | fp16/bf16, batch 8, grad-accum 4, seq 512: fits; Kaggle is faster | batch 16 |
| Local 3–4B agent model at 4-bit | about 2–3 GB, cannot share the GPU with Listen; run it only when the worker is idle, or use a hosted LLM | same |

Kaggle: about 30 GPU hours a week, 12-hour sessions. Budget: tab LM about 4–6 h, benchmark Listen pass about 2–3 h. Save checkpoints to `/kaggle/working` every 30 minutes; sessions can die.

## 3. Schedule risks

| Risk | Early sign | What to do |
|---|---|---|
| Core not done by day 5 | No playable level-1 tab at end of day 5 | Stop. Day 6 becomes "fix core". Indian features shrink to Sa-capo + drone only. |
| DadaGP no reply | No reply by day 5 | Day 5 decision: SynthTab annotations if downloadable without audio, else physics-only and LM = future work. Do not let this eat day 7. |
| Day 7 overload (LM + metrics) | Metrics not done by day 7 evening | Metrics win. LM training can run on day 8 night. |
| Days 9–11 overload | Backend not deployable by day 10 night | Ship the frontend as one page; skip GP export; agent becomes a fixed set of buttons ("easier", "no capo", "harder") that call the same tools. |
| Pilot study too small | Under 8 people by day 12 | Recruit from day 1. Report automatic metrics as the main result, pilot as anecdotal. |
| arXiv endorsement | No endorser by day 12 | Ask on day 1–3. Fallback: post on day 15 to a personal page/GitHub release and submit to arXiv when endorsed. arXiv moderation can also add 1–2 days before it appears. |
| Ethics | College requires approval for human studies | Ask on day 1. At minimum: consent text, no personal data beyond hand span/guitar/level, anonymous IDs, right to withdraw. |
| Melody bad on Indian songs | Melody accuracy far below Western | Tune RMVPE voicing threshold and gamak segmentation; report honestly. |
| Chord flicker on film songs | Many chord changes per bar | Smooth per half-bar with HMM-style hysteresis; drone fallback. |
| Next.js + alphaTab bundling | Fonts/worker/soundfont 404s | Client-only dynamic import; copy alphaTab assets to `public/`; if stuck after 1 hour, embed the static viewer page in an iframe. |
| Windows tooling | RQ, Redis, Demucs I/O issues | Develop in WSL2. |

## 4. Cut order (from the brief, with details)

1. **Agent** → replace with three buttons calling the same tool functions.
2. **Tab LM** → physics-only; re-rank ablation becomes "future work".
3. **Guitar Pro export** → keep alphaTex + MusicXML (MusicXML is cheap via music21 or a hand-written writer).
4. **Levels 2 and 4** → keep 1, 3, 5. The level slider snaps to 1/3/5.

Never cut: hand model in mm, Viterbi arranger, capo search, Sa-capo + drone mode, the 6 metrics, baselines 1–3, the benchmark.

## 5. Decision points (put them in your calendar)

| When | Decision | Default if no info |
|---|---|---|
| Day 1 | 4 GB or 6 GB VRAM | 4 GB settings |
| Day 1 | Code licence (MIT or Apache-2.0) | MIT |
| Day 1 | Final 20 songs | Brief's mix; 3 of them for smoke tests |
| Day 5 evening | LM data source | Physics-only |
| Day 5 evening | Core milestone met? | If not, day 6 = fix core |
| Day 9 | Hosting | One CPU Docker host; laptop + tunnel as backup |
| Day 11 | Agent LLM | Hosted Claude through the Anthropic SDK; Ollama for local dev |
| Day 12 | Enough participants? | Report as anecdotal |
