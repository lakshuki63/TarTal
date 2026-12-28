# Stage 10 · Web app

- Date: 2026-12-28 · Built on `feat/backend-api` (3f1dafc), which was not merged yet
- Status: Done-when 5/5 with a stand-in song. Open: one real song through the real models and the web app

## What was built

- `web/`: Next.js 16 app. Upload with progress; the tab with playback, speed, looping by part or by
  dragging, metronome; level, hand span, guitar and capo; MIDI and alphaTex download; a page that
  measures the hand.
- The browser only talks to the web app, which passes `/api` on. The owner cookie is first-party.
- The hand profile and the list of recent songs stay in the browser. The server never gets a file name.
- `scripts/demo_backend.py`: the real API with a stand-in for Listen (Ode to Joy), for development
  and the browser test. `docker/web.Dockerfile` and a `web` service in the compose file; a `web` CI job.

## What was run

```
cd web && pnpm typecheck && pnpm lint && pnpm test && pnpm e2e
uvicorn tartal.api.main:app + huey_consumer (Listen replaced by the demo song) + redis-server on Linux
python scripts/api_smoke.py --url <the standalone web server>
```

## Done when

| Item | Result |
|---|---|
| Upload the golden clip, see progress, see the tab, play it | Pass in Chromium, desktop and phone size. The clip was uploaded, but the tab is the demo song's |
| Level 1 to 5 changes the tab within about 1 s | Pass: 0.06-0.22 s in the API on a 4-minute demo song with a fixed capo, plus a 0.25 s wait for the slider |
| Span 120 to 80 mm changes shapes | Tested from 120 to 60 mm: the tab changes. At 80 mm it changes at levels 4 and 5 of the demo song |
| `geometry.ts` matches Python | Pass: 126.57, 67.05 and 116.83 mm |
| Playwright smoke test | 8 of 8 (4 tests, 2 screen sizes) |

## Worth knowing

1. **The capo is searched once, then kept** while level and hand change, because the search takes
   3-15 s on long songs (stage 9). "Find the easiest" searches again.
2. Real songs are heavier than the demo song: stage 9 measured 0.4-2.3 s per level with a fixed capo.
3. alphaTab is loaded as a plain script from `public/alphatab/`; bundling breaks its workers.
4. The API behind the web app sees every upload as coming from the web container. The compose file
   lets it trust `X-Forwarded-For` from private networks, so the upload limit stays per person. At
   deployment (11b) the outer proxy must set that header itself, or a client could fake it.

## Differences from the spec

- No Sa override: the API does not take one.
- The hand test also offers frets 1 and 3, for small hands.
- The chat box waits for stage 11a.

## Next steps

- Run one real song through `docker compose -f docker/compose.yaml up --build`.
- Stage 11a: chat agent under the tab.
