# Day 9 · Backend API, queue, caching, limits, Docker

**Branch:** `feat/backend-api` · **Session:** `claude -n backend` · **Depends on:** days 2, 8

## Goal
FastAPI service + RQ worker + Redis, running with `docker compose up`, implementing 01-interfaces §7 with the production checklist: limits, queue with progress and timeout, cache by hash, delete audio after processing, structured logs, readable errors, CI.

## Files to create
`src/tartal/api/{main,jobs,worker,settings,storage,errors,security}.py`, `docker/api.Dockerfile`, `docker/worker.Dockerfile` (CPU and optional CUDA variant), `docker/compose.yaml`, `tests/api/test_*.py`, `tests/test_prod_licences.py`, `.github/workflows/ci.yml` (add API tests + docker build), Playwright check that alphaTex loads (optional, see Steps 9).

## Steps
1. **Settings** (pydantic-settings, env vars): `MAX_UPLOAD_MB=20`, `MAX_DURATION_S=360`, `JOB_TIMEOUT_S=900`, `DATA_DIR`, `REDIS_URL`, `TARTAL_USE_LM=false`, `DEVICE=cpu|cuda`, `DELETE_AUDIO=true`, `RATE_LIMIT=5/hour/ip`.
2. **Upload** `POST /api/jobs`: stream to a temp file with a size cap; `ffprobe` checks it is audio and ≤ 6 min; sha256; if a lead sheet for that sha exists → job is instantly `done` (cache hit). Create `job_id` (uuid4) and `owner_token` (secrets.token_urlsafe), store in Redis with TTL 24 h.
3. **Worker** (`rq`, job timeout from settings): runs `listen()` with a progress callback that writes `{stage, progress}` to Redis; on success saves the lead sheet; **deletes the uploaded audio and stems** when `DELETE_AUDIO`; on failure stores an error code.
4. **Tab endpoint** `GET /api/jobs/{id}/tab`: validates params (level 1–5, span 60–150 mm, scale 540–680 mm, capo auto/0–7), runs `arrange()` synchronously in a thread pool, returns Tab IR + alphaTex. LRU-memoise by request hash.
5. **Export** alphaTex / MIDI now; MusicXML (simple writer or music21) if time; Guitar Pro is cut-first.
6. **Security:** owner token required on all job routes (cookie or `Authorization: Bearer`); no listing endpoint; CORS limited to the frontend origin; rate limit uploads per IP (slowapi).
7. **Errors and logs:** error codes from 01-interfaces §7 with friendly messages; JSON logs (structlog) with job_id, stage, durations; never log audio content or file names in production.
8. **Docker:** multi-stage, `uv sync --frozen --no-dev`, non-root user, weights fetched at build or first start into a volume; ffmpeg from apt. Compose: `api`, `worker`, `redis`, volume `data`. GPU variant uses `nvidia/cuda` base and `deploy.resources.reservations.devices` for local runs.
9. **Licence CI guard** (`tests/test_prod_licences.py`): fails if `madmom` or MuScriptor is importable in the prod environment, if `data/saraga` is in the build context, and if any prod package is missing from `THIRD_PARTY_NOTICES.md`. Add a `.dockerignore` that excludes `data/`, `notebooks/`, `paper/`.
10. Optional: Playwright test that loads `tools/viewer` with the golden alphaTex and asserts no console errors.

## Tests / done when
- [ ] `docker compose up` → upload golden clip with curl → poll status → get tab → audio files gone from disk.
- [ ] Tests: 413 for > 20 MB, 422 for non-audio, `AUDIO_TOO_LONG` for > 6 min, 403 with wrong owner token, cache hit on re-upload, timeout produces `TIMEOUT`.
- [ ] CI runs unit + API tests (with Listen mocked) and builds the image.
- [ ] Licence guard test passes.

## Licence notes
Production image: only rows marked "Yes" in the licence register. `TARTAL_USE_LM=false` until DadaGP terms allow it.

## Risks and cuts
- Windows: run all of this in WSL2/Docker; RQ does not work on native Windows.
- CPU Listen is slow (minutes): fine with a progress bar; tell users the expected time.
- Cut: MusicXML/GP export, rate limiting (keep size/duration limits).

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/01-interfaces.md (§7, §8), docs/plan/02-risks-and-licences.md and
docs/plan/stages/09-backend.md. Plan the FastAPI + RQ + Redis backend with Docker Compose: upload limits,
audio-hash cache, progress in Redis, per-job timeout, deletion of audio after Listen, owner-token access,
readable error codes, JSON logs, and a CI test that fails if research-only components are in the prod
environment. Mock Listen in API tests so CI runs on CPU without weights.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/09-backend/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
