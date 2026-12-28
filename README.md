# TarTal

Any song, including Indian film and classical music, turned into guitar tabs that fit **your** hand: hand span in millimetres, your guitar's scale length, and a level from 1 (beginner) to 5.

> Status: stage 11a (chat agent). The public demo comes next.

## How it works

```
audio ─► Listen (GPU, once per song) ─► lead sheet JSON ─► Arrange (CPU, < 2 s) ─► tab JSON ─► alphaTex viewer
                                                            ▲
                                       hand span (mm) + scale length + level
```

Contracts between the blocks are the pydantic models in [`src/tartal/schema/`](src/tartal/schema/); example JSON in [`tests/fixtures/schema/`](tests/fixtures/schema/).

## Architecture

```mermaid
flowchart TB
    U([User]) -->|upload mp3/wav| WEB

    subgraph CLIENT["Client: Next.js + alphaTab"]
        WEB[Web UI<br/>upload, level slider, calibration]
        VIEW[alphaTab viewer<br/>tab render + playback]
        CHAT[Chat panel]
    end

    subgraph SERVER["Backend: FastAPI + Huey + Redis (Docker Compose)"]
        API[FastAPI<br/>REST + job status]
        Q[(Redis<br/>Docker container)]
        W[Huey worker<br/>1 thread, GPU]
        AG[Agent<br/>Claude / Ollama<br/>picks parameters only]
        STORE[(Storage + cache<br/>keyed by audio SHA-256)]
    end

    WEB --> API
    CHAT --> AG --> API
    API --> Q --> W
    W <--> STORE

    subgraph LISTEN["1 · Listen (src/tartal/listen)"]
        direction LR
        L1[ffmpeg decode] --> L2[Demucs htdemucs_6s<br/>stem separation]
        L2 --> L3[Beat This!<br/>beats, tempo, meter]
        L2 --> L4[RMVPE<br/>vocal melody]
        L2 --> L5[Chord recogniser<br/>+ chroma confidence]
        L2 --> L6[Basic Pitch<br/>bass notes]
        L3 & L4 & L5 & L6 --> L7[Key, sections<br/>Indian: tonic, raga, gamak, tala]
    end

    W --> L1
    L7 --> LS[/leadsheet.json/]

    subgraph ARRANGE["2 · Arrange (src/tartal/arrange + hand + lm)"]
        direction LR
        A0[Hand profile + level L1–L5] --> A1
        A1[Capo search] --> A2[Candidate positions<br/>string × fret per event]
        A2 --> A3[Hand model<br/>span, fingers, barre rules]
        A3 --> A4[k-best Viterbi<br/>per 8-bar phrase]
        A4 --> A5[Tab LM re-rank<br/>trained on DadaGP]
    end

    LS --> A1
    A5 --> TAB[/tab.json<br/>with cost breakdown/]

    subgraph RENDER["3 · Render (src/tartal/render)"]
        R1[alphaTex]
        R2[MIDI / FluidSynth audio]
        R3[MusicXML / Guitar Pro]
    end

    TAB --> R1 & R2 & R3
    R1 --> VIEW
    R2 --> VIEW

    subgraph EVAL["Evaluation (stages 7, 8, 12)"]
        E1[Metrics + difficulty]
        E2[Baselines + benchmark]
    end
    TAB -.-> E1 --> E2

    classDef done fill:#d4f4dd,stroke:#2e7d32,color:#000
    classDef todo fill:#eeeeee,stroke:#9e9e9e,color:#000
    class L1,L2,L3,L4,L5,L6,A0,A1,A2,A3,A4,R1,R2,API,Q,W,STORE,E1,E2,WEB,VIEW,AG,CHAT done
    class A5,R3 todo
```

Legend: **green** boxes are built, **grey** boxes are planned. Uncoloured boxes are data artefacts or external.

## Setup

Needs [uv](https://docs.astral.sh/uv/). uv installs Python 3.11 itself.

```bash
uv sync                      # core + dev (what CI uses)
uv run pre-commit install
uv sync --extra models       # GPU models: torch 2.5.1 (CUDA 12.4), Demucs, Beat This!, Basic Pitch (ONNX), chords
uv run --extra models python scripts/fetch_weights.py   # RMVPE weights (+ warms Demucs / Beat This! caches)
```

The `Makefile` wraps these (`make setup`, `make setup-models`, `make weights`). On native Windows use `mingw32-make` or run the `uv` commands directly.

Development happens on native Windows; no WSL distro is needed. From stage 9 the job queue needs Redis, which runs as one Docker Desktop container:

```bash
docker run -d --name tartal-redis -p 6379:6379 --restart unless-stopped redis:7-alpine
```

The worker is [Huey](https://huey.readthedocs.io/) with a thread worker (`huey_consumer tartal.api.tasks.huey -k thread -w 1`), which runs the same on Windows and in the Linux deploy image. RQ is not used because it needs `fork()`. If Docker is unavailable, [Memurai](https://www.memurai.com/) is a Redis-compatible server for Windows. Deployment uses `docker compose up` (API, worker, Redis).

## Backend

Everything in containers, on the CPU. The first start downloads about 320 MB of model weights into a volume:

```bash
docker compose -f docker/compose.yaml up --build     # then open http://localhost:3000
python scripts/api_smoke.py          # uploads the golden clip, waits, fetches the tab
```

With an NVIDIA GPU add `-f docker/compose.gpu.yaml`. For development on Windows, start the Redis container above and run in two terminals:

```bash
uv run --extra models uvicorn tartal.api.main:app --reload
uv run --extra models huey_consumer tartal.api.tasks.huey -k thread -w 1
```

```bash
curl -F file=@song.mp3 -F level=1 localhost:8000/api/jobs     # -> job_id, owner_token
curl -H "Authorization: Bearer $TOKEN" localhost:8000/api/jobs/$JOB              # status, progress
curl -H "Authorization: Bearer $TOKEN" "localhost:8000/api/jobs/$JOB/tab?level=3&span=90"
curl -OJ -H "Authorization: Bearer $TOKEN" "localhost:8000/api/jobs/$JOB/export?fmt=midi"
```

Interactive docs are at `/docs`. Uploads are limited to 20 MB and 6 minutes. The uploaded file and its separated stems are deleted as soon as the analysis ends, whether it worked or not; only the analysis (notes, chords, beats) is kept. Settings are environment variables, listed in [`.env.example`](.env.example).

## Web app

Next.js in [`web/`](web/): upload with progress, the tab with playback, level, hand span, guitar and capo, and a page that measures your hand. The browser only talks to the web app, which passes `/api` on to the backend. Needs Node 22 and [pnpm](https://pnpm.io/) 10.

```bash
cd web
pnpm install          # also copies alphaTab's player, font and sounds into public/alphatab
pnpm dev              # http://localhost:3000, with the backend on port 8000
```

To work on the web app without models, a GPU or Redis, start the backend with a stand-in song instead: `uv run python scripts/demo_backend.py`. Checks: `pnpm typecheck`, `pnpm lint`, `pnpm test`, `pnpm e2e` (builds the app and drives it in a browser). `TARTAL_API_URL` sets another backend address; it is read when the app is built.

## Chat agent

A box on the song page takes requests such as "make part 3 easier", "I don't have a capo", "why is bar 12 hard?" or "plan a week of practice". A language model picks the settings, the arranger writes the tab, and the model says what changed. It never writes notes: a reply that contains tab is dropped. Every change can be undone.

The chat is off, and its box hidden, until a model is set up in `.env`:

| Model | Settings |
|---|---|
| Claude (default `claude-opus-5-5`) | `ANTHROPIC_API_KEY`; optional `TARTAL_LLM_MODEL=claude-haiku-5-5` for a lower cost |
| Local, free, through [Ollama](https://ollama.com/) | `TARTAL_LLM=ollama`, `TARTAL_LLM_MODEL=qwen3:4b`; waits while a song is being analysed, because both need the GPU |

The model gets the player's message, up to six earlier ones, the settings and a list of the song's parts. It never gets audio, the file name or the tab. `uv run python scripts/agent_eval.py` tests the configured model with 20 messages and writes `results/11a-agent/agent-eval.md`.

## Commands

| Command | What it does |
|---|---|
| `make test` | CPU tests (skips `gpu` / `slow`) |
| `make lint` | ruff + mypy |
| `make smoke` | runs the 5 pretrained models on 3 songs, writes `results/01-setup/smoke.md` |
| `uv run --extra models tartal listen song.mp3 [--force step] [--out ls.json]` | audio → lead sheet JSON in `data/cache/{sha}/leadsheet@1.0.json`; every step cached by audio hash (a repeat run takes well under 2 s) |
| `uv run --extra models python scripts/listen_timings.py` | per-step listen timings on 3 manifest songs → `results/02-listen-pipeline/timings.md` |
| `uv run tartal arrange ls.json --level 3 --span 100 --scale 648 [--capo 0] [--texture melody] [--out tab.json]` | lead sheet → tab JSON (melody + bass, fitted to the hand span in mm; capo search arrives in stage 5) |
| `uv run tartal render tab.json [--alphatex tab.alphatex] [--html tab.html]` | tab → alphaTex (alphaTab 1.9.0) and/or a self-contained viewer page with playback (opens in any browser; needs internet for the alphaTab CDN) |
| `uv run python scripts/arrange_timings.py` | arranges the cached lead sheets at levels 1/3/5 → `results/04-arranger-v1/timings.md`, viewer pages in `data/results/04-arranger-v1/` |
| `node scripts/check_alphatex.mjs <alphaTab.mjs> file.alphatex` | parses alphaTex with alphaTab's own importer and reports errors (instructions at the top of the script) |
| `tartal --version` | CLI; `eval`, `bench` arrive in later stages |

Test songs go in `data/songs/` (gitignored) with `data/songs/manifest.csv`:

```
id,title,artist,language,category,source,duration_s,notes
IN-01,...,...,hi,film,in01.mp3,212,
```

`source` is the file name inside `data/songs/`. Only audio you own; never commit audio.

## Licences

Code: MIT ([LICENSE](LICENSE)). Models and libraries: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). madmom and MuScriptor are never installed (a test enforces it).
