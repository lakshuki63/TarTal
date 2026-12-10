# Day 1 · Setup and data requests

**Branch:** `chore/setup` · **Session:** `claude -n setup` · **Depends on:** nothing

## Goal
A repo you can build on for 14 more days: Python env with CUDA, project skeleton, CI, every pretrained model running once on 3 songs, and every slow outside-world request sent.

## Inputs
- This planning package and the brief.
- 20 test songs as audio files you own (10 Indian, 10 Western, per brief section 6). Put them in `data/songs/` (gitignored). Write `data/songs/manifest.csv`: `id,title,artist,language,category,source,duration_s,notes`.

## Outputs
- Working skeleton from `00-brainstorm-and-plan.md` §5 (empty modules with docstrings are fine).
- `make setup`, `make test`, `make lint`, `make smoke` work.
- `notebooks/01_models_smoke.ipynb` (or `scripts/smoke_models.py`) runs Demucs, Beat This!, RMVPE, chord recogniser, Basic Pitch on 3 songs and prints timing and peak VRAM for each.
- `tests/fixtures/golden.wav`: a 30-second clip you are allowed to commit (record yourself playing or humming a melody over a few chords, or use a public-domain recording).
- `THIRD_PARTY_NOTICES.md` started; `LICENSE` added.

## Files to create
`pyproject.toml`, `uv.lock`, `.python-version` (3.11), `Makefile`, `.gitignore` (data/, *.wav, *.mp3, *.pt, *.onnx, .env, node_modules; do **not** ignore `results/` or `docs/progress/`), `.env.example`, `src/tartal/__init__.py`, `src/tartal/cli.py` (Typer, `tartal --version`), `src/tartal/schema/*.py` (pydantic models from 01-interfaces, can be partial), `tests/unit/test_schema.py`, `.github/workflows/ci.yml` (uv sync, ruff, pytest, CPU only), `scripts/smoke_models.py`, `scripts/fetch_weights.py`, `THIRD_PARTY_NOTICES.md`, `LICENSE`, `README.md`.

## Steps
1. Machine: install WSL2 Ubuntu, NVIDIA driver on Windows, CUDA works inside WSL (`nvidia-smi` in WSL). Clone repo into `~/tartal` in WSL. Note VRAM in the brief's open questions.
2. `uv init`, Python 3.11, add deps: `torch` + `torchaudio` (CUDA build, pin a version Demucs 4.0.1 works with), `demucs==4.0.1`, `beat-this`, `rotary-embedding-torch einops soxr tqdm`, `basic-pitch` (ONNX backend), `librosa soundfile numpy scipy numba pydantic typer rich pyyaml mir_eval pretty_midi`, dev: `pytest ruff mypy`.
3. Chord recogniser: install from codeberg `zopieux/chord_recognition` pinned to a commit (`uv add git+https://codeberg.org/zopieux/chord_recognition@<commit>`).
4. RMVPE: vendor the minimal inference code under `src/tartal/listen/_rmvpe/` with its Apache-2.0 header; `scripts/fetch_weights.py` downloads the weight file into `~/.cache/tartal/` and checks a SHA-256.
5. Smoke script: for each model, load → run on 3 songs → print seconds and `torch.cuda.max_memory_allocated()` → free memory. Demucs with a small `segment` if 4 GB.
6. Schema models + one round-trip test (JSON → model → JSON).
7. CI on GitHub Actions: CPU-only, does not download big weights (mark model tests `@pytest.mark.gpu` / `@pytest.mark.slow` and skip in CI).
8. Start `THIRD_PARTY_NOTICES.md` from the licence register.

## Outside-world tasks (do these yourself today; Claude can draft the texts)
- Email DadaGP authors: access request, intended use (research + possible demo), **explicit question about commercial use of a model trained on it**.
- Request Saraga access if needed (via mirdata / Zenodo / Dunya).
- Email a professor: arXiv endorsement (cs.SD or eess.AS), offer adviser/co-author credit.
- Ask college about ethics requirements for an anonymous online pilot study.
- Post a recruitment message for 8–12 guitarists (beginners + intermediates); collect name, contact, guitar type, level.

## Tests / done when
- [ ] `nvidia-smi` works in WSL; VRAM recorded.
- [ ] `make test` green locally and in CI.
- [ ] Smoke script runs all 5 models on 3 songs; timings and VRAM pasted into `results/01-setup/smoke.md`.
- [ ] Golden clip committed; manifest has 20 songs (or a list of what is missing).
- [ ] Four emails sent and recruitment post out.

## Licence notes
Check: Beat This! called with `dbn=False`; madmom not installed. Record each model's version, URL and licence in `THIRD_PARTY_NOTICES.md`. Do not commit songs or weights.

## Risks and cuts
- torch/torchaudio vs Demucs incompatibility: load audio with `soundfile`, call `demucs.apply.apply_model` with a tensor; avoid `torchaudio.load`.
- Basic Pitch install pulls TensorFlow: install with the ONNX extra only.
- Song collection taking long: start with 6 (3 Indian, 3 Western), finish by day 6.

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/README.md, docs/plan/00-brainstorm-and-plan.md, docs/plan/01-interfaces.md,
docs/plan/02-risks-and-licences.md and docs/plan/stages/01-setup.md.
We are on branch chore/setup in WSL2 Ubuntu. Plan this stage only: Python 3.11 with uv, the repo skeleton
from 00 §5, pydantic schema models from 01-interfaces, Makefile targets, CPU-only GitHub Actions CI,
a model smoke script for the 5 pretrained models that prints time and peak VRAM, and THIRD_PARTY_NOTICES.md.
Never install madmom. Mark GPU/slow tests so CI skips them. Show me the plan before writing files.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/01-setup/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
