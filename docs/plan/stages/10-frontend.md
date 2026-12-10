# Day 10 · Frontend

**Branch:** `feat/frontend` · **Session:** `claude -n frontend` · **Depends on:** day 9

## Goal
A clean Next.js app: upload with progress, alphaTab viewer with playback/loop/speed, level slider, hand calibration, guitar and tala pickers. Two pages are enough.

## Pages and components
- `/` Upload: drag-and-drop, file checks client-side (type, ≤ 20 MB), profile panel (span, guitar type → scale length, level), optional "Indian song" toggle with tala picker and Sa override. Shows job progress by polling `GET /api/jobs/{id}` every 2 s (stage names in plain words: "Separating instruments", "Finding the beat", …).
- `/jobs/[id]` Viewer: `TabViewer` (alphaTab), toolbar (play/pause, loop selection, speed 50–100 %, metronome), `LevelSlider` (1–5, snaps to 1/3/5 if levels cut), `HandPanel` (span, scale length, capo auto/0–7), `ExportMenu`, `ChatBox` placeholder (wired on day 11), warnings banner (e.g. "melody taken from instruments in section P3").
- `/calibrate` (or a modal): explains frets 1+4, 1+5, 2+6 on the low E string; the user picks the widest comfortable; we compute span in mm for their scale length with the same formula (shared TS port of `fret_pos_mm`, with a unit test that matches Python values). Saved in localStorage.

## Files
`web/` (Next.js App Router, TypeScript, Tailwind), `web/lib/api.ts`, `web/lib/geometry.ts` (+ test), `web/components/{TabViewer,LevelSlider,HandPanel,Upload,Progress,ExportMenu,ChatBox}.tsx`, `web/public/alphatab/` (copied fonts/soundfont), `docker/web.Dockerfile`, add `web` to compose.

## Steps
1. `pnpm create next-app web` (TypeScript, App Router, Tailwind). Pin versions.
2. alphaTab: `@coderline/alphatab` pinned. Load it **client-only** (`dynamic(() => import(...), { ssr: false })`). Copy its font and soundfont files into `public/alphatab/` with a postinstall script and set `core.fontDirectory` and `player.soundFont` to those paths; enable the player worker. If the alphaTab bundler plugin does not work with your Next.js bundler (newer Next.js uses Turbopack by default), use the manual copy approach rather than fighting it.
3. `TabViewer` takes alphaTex text → `api.tex(text)`; re-renders on level/hand changes (debounce 300 ms; tab endpoint is fast).
4. Level slider and hand panel call `/api/jobs/{id}/tab` with new params; show a small "arranging…" state.
5. Calibration page + geometry TS port with tests (`vitest`).
6. Basic accessibility: keyboard-operable controls, labels, readable contrast. Mobile layout: viewer full width, panels collapse.
7. Legal text in the footer: tabs are private to the uploader; audio deleted after processing; upload only music you have the right to use.

## Tests / done when
- [ ] Upload golden clip → progress → viewer shows tab and plays it.
- [ ] Moving the slider from 1 to 5 visibly changes the tab within ~1 s.
- [ ] Changing span from 120 to 80 mm changes shapes on a song with stretches.
- [ ] `geometry.ts` test matches Python for the brief's 3 reference values.
- [ ] Playwright smoke test (upload → viewer) passes locally.

## Licence notes
alphaTab MPL-2.0 unmodified. Check the licence of alphaTab's bundled soundfont before going public and list it in notices.

## Risks and cuts
- alphaTab + Next.js asset issues: timebox to 1 hour, then embed `tools/viewer/index.html` in an iframe and pass alphaTex via `postMessage`.
- Cut: calibration as a modal on the viewer page instead of its own page; export menu only alphaTex + MIDI.

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/01-interfaces.md (§4, §7) and docs/plan/stages/10-frontend.md.
Plan a small Next.js (App Router, TS, Tailwind) frontend: upload with progress polling, a /jobs/[id] viewer
with alphaTab loaded client-only from a pinned version and its fonts/soundfont served from public/,
level slider, hand panel, calibration with a TS port of the fret formula tested against Python values,
and a chat box placeholder. Timebox alphaTab bundling problems to 1 hour; fallback is an iframe of
tools/viewer. Add one Playwright smoke test.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/10-frontend/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
