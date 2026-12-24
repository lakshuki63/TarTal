# Stage 9 · Backend API, queue, caching, limits, Docker

- Date: 2026-12-24 · Branch: `feat/backend-api` (from `main` 448da45) · Code commit: `095306f`
- Status: wip, Done-when 3/5. Open: golden clip with a real Redis container on native Windows, and
  through `docker compose` (both need Docker Desktop, which was off)

## What was built

- FastAPI service: upload a song, poll the job, get the tab, export alphaTex or MIDI, health check.
- Huey worker (one thread) that runs Listen, reports progress and enforces a job timeout.
- Upload size, duration and rate limits; a private token per job, stored only as a hash.
- Lead sheets cached by audio hash and Listen options. Uploads and stems are deleted after the job.
- Two CPU images (API without torch, worker with the models), a compose file and a GPU override.
- Licence guard for the packages in the production images.

## What was run

```
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest                                              # CPU tests, in five parallel groups
uv run --extra models pytest -m "gpu or slow"              # Listen and arranger parts, run separately
uv run python scripts/check_prod_licences.py --lock uv.lock
uv run python scripts/api_latency.py --repeat 2            # tab_latency.csv, run alone
```

Config: defaults in `.env.example` (`TARTAL_USE_LM=false`).

## Checks

| Check | Result |
|---|---|
| CPU tests (local) | 1084 passed |
| GPU/slow Listen tests | 4 passed, 1 skipped (synthetic clip only) |
| Slow arranger timing tests | 10 passed |
| ruff, mypy | clean |
| Licence guard on `uv.lock` | ok, 101 packages |
| CI on `095306f` | passed: tests; both images built; licence guard inside them; API + real Redis smoke, without Listen |
| Native Windows, real models on GPU, golden clip | passed, with fakeredis's TCP server in place of Redis |

In the native run the tab took 0.61 s, then 0.01 s from memory; re-uploading the clip was a cache hit
in 0.10 s; a request without the token got 403; no upload or stems were left on disk.

## Tab latency

`scripts/api_latency.py`, best of 2, run alone, seconds (`tab_latency.csv`):

| Song | Length s | Level | Capo auto | Capo fixed |
|---|---|---|---|---|
| golden | 25 | 1 / 3 / 5 | 0.21 / 0.43 / 0.48 | 0.03 / 0.05 / 0.06 |
| S06 | 272 | 1 / 3 / 5 | 2.96 / 8.61 / 15.50 | 0.39 / 1.09 / 2.28 |
| S10 | 264 | 1 / 3 / 5 | 3.47 / 7.47 / 6.59 | 0.38 / 0.98 / 0.77 |

## What looked wrong / worth knowing

1. **Automatic capo is too slow for a live slider** on 4-minute songs: 3-15 s against a target of
   about 1 s. With a fixed capo it is 0.4-2.3 s.
2. Crash clean-up tried to delete the uploads folder itself; fixed, and covered by the tests.
3. Not run yet: real Redis on native Windows, a full song job inside the containers, and the GPU image.

## Differences from the spec

- Settings use the `TARTAL_` prefix (plus `REDIS_URL`).
- The rate limit uses Redis directly instead of slowapi.
- The API image has no torch, so there are two images. The GPU image uses the Python base image.
- MusicXML and Guitar Pro export are cut. `/chat` waits for stage 11a.

## Next steps

- Run `docker compose -f docker/compose.yaml up --build`, then `python scripts/api_smoke.py`.
- Stage 10: keep the capo fixed while the level or span slider moves; search for a capo on request.
