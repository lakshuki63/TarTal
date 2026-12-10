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
