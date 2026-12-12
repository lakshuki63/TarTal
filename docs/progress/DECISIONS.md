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
