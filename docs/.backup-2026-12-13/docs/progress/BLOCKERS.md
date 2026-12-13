# TarTal — blockers and open questions

> Anything waiting on a person, an answer or a resource. `/start-task` shows the open ones that affect the stage. Move items to "Resolved" with the date and outcome.

## Open

| Opened | Item | Waiting on | Affects stage | Deadline / fallback |
|---|---|---|---|---|
| 2026-12-10 | DadaGP access + commercial-use terms | DadaGP authors | 7b, 8, prod | Day 5: SynthTab or physics-only |
| 2026-12-10 | Saraga access | dataset maintainers | 6, 12 | Report Sa error on other annotated audio or skip |
| 2026-12-10 | arXiv endorsement | professor | 15 | Post preprint on GitHub; submit when endorsed |
| 2026-12-10 | Ethics requirement for pilot study | college | 13 | Consent text + anonymous data minimum |
| 2026-12-10 | Final list of 20 test songs | you | 1, 6, 12 | Start with 6 |
| 2026-12-10 | Demo hosting choice | you | 9, 11b | Laptop + tunnel |
| 2026-12-10 | Licence of chord-recogniser weights (codeberg port) | check original ISMIR2019 repo | 9 (prod image) | Keep out of prod until confirmed |
| 2026-12-12 | No WSL2 Ubuntu distro (`wsl --install -d Ubuntu`) | you | 9, 11b | Docker Desktop's Linux containers |
| 2026-12-12 | Key estimate weak (S02 gave E minor, should be A minor); meter 3/8 read as 2 beats/bar | stage 6 / 7a | 5 (capo), 6 | Krumhansl as is; revisit with Sa/bass-weighted chroma |
| 2026-12-12 | Solo-instrument recordings: `htdemucs_6s` does not isolate a solo guitar (golden clip spread over vocals/other/piano, guitar stem ~0), so stem-based melody/chords/bass see only fragments. Add a solo-instrument mode: if drums+bass stems are near-silent, run melody (Basic Pitch skyline), chords and bass on the full mix; test on several solo guitar/piano songs | stage 6 / 7a (needs solo-instrument songs in the manifest) | 4 (arranger input quality), 6, 12 | Current behaviour: RMVPE on vocals stem + per-section Basic Pitch fallback |

## Resolved

| Opened | Resolved | Item | Outcome |
|---|---|---|---|
| 2026-12-10 | 2026-12-12 | RTX 3050 VRAM | 6 GB (`nvidia-smi`); 6 GB settings |
| 2026-12-12 | 2026-12-12 | ffmpeg not installed | `winget install Gyan.FFmpeg` (9.1); on PATH in new shells |
| 2026-12-12 | 2026-12-12 | Golden clip `tests/fixtures/golden.wav` | Owner's 25 s recording (AAC, converted to WAV); golden lead sheet regenerated; commit 6e64c17 |
