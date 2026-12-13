# Day 11 · Arrangement agent and deploy — MILESTONE: demo site live

Two branches: `feat/agent` (morning, session `claude -n agent`), `chore/deploy` (afternoon, session `claude -n deploy`).
**Depends on:** days 9, 10. **Evening:** send the pilot-study form (see day 13), using tabs from your local runs.

---

## 11A · Agent

### Goal
A chat box under the tab. The LLM turns a request ("make the chorus easier", "I don't have a capo") into a tool call; our arranger does the work; the agent explains what changed. **The LLM never writes notes or frets.**

### Tools (JSON Schema, strict)
```json
regenerate   { "sections": ["P3","P4"] | null, "level": 1-5 | null, "texture": "...|null", "capo": "auto|0-7|null", "span_mm": number|null }
explain_shape{ "bar": int }                                  -> text built from tab.cost + fingering (span mm, fingers, barre, why chosen)
practice_plan{ "days": 1-30 }                                -> plan built from difficulty per section (hardest bars first, tempo ramps)
```
`regenerate` returns new params; the backend runs `arrange()` and sends back the new tab + a diff summary (bars changed, max span before/after, capo before/after).

### Files
`src/tartal/agent/{tools,llm,agent}.py`, `POST /api/jobs/{id}/chat` in `api/main.py`, `web/components/ChatBox.tsx`, tests with a fake LLM.

### Steps
1. `tools.py`: pure functions over (lead sheet, current params, current tab). Validate every argument against the schema and clamp to allowed ranges; reject anything else.
2. `llm.py`: provider adapter with one interface `complete(messages, tools) -> ToolCall | Text`.
   - **Hosted (demo default):** Anthropic Python SDK (`anthropic`), Messages API with tool use and a manual loop (max 3 tool rounds), `tool_choice: auto`, `strict: true` on tool definitions, adaptive thinking with low effort. Model ID from env `TARTAL_LLM_MODEL`, default `claude-opus-5-5`; set `claude-haiku-5-5` for lower cost. Credentials from `ANTHROPIC_API_KEY` in the server's env (or `ant auth login` on your own machine).
   - **Local (dev, free):** Ollama with a 3–4B instruct model at 4-bit through its OpenAI-compatible or native API. Runs only when the Listen worker is idle (VRAM).
3. System prompt: explain the tools, the levels table and textures, section ids, and the rule "never output tab notes; always call a tool to change the tab". Include current params and section list in each request (not the whole tab).
4. Guardrails: max message length 500 chars; per-job chat rate limit; no audio or file names sent to the LLM; if the LLM returns text that contains tab-like content, drop it and ask it to call a tool.
5. ChatBox: shows the reply and a "changes applied" chip; undo button restores the previous params.

### Done when
- [ ] Fake-LLM tests: "easier chorus" → `regenerate(sections=[chorus ids], level=current−1)`; "no capo" → `capo=0`; "why is bar 12 hard" → `explain_shape(12)`.
- [ ] Live test with the hosted model on 5 phrasings each; log success rate in `results/11a-agent/agent-eval.md`.
- [ ] Out-of-range requests ("level 9") are clamped and explained.

---

## 11B · Deploy

### Goal
`docker compose up` on a host, reachable by URL, with HTTPS. README with setup and demo GIF placeholder.

### Steps
1. Choose host (decided on day 9). Default: one small CPU VM or a free container host that supports Docker with ≥ 8 GB RAM; Listen runs on CPU (expect a few minutes per song). Backup: your laptop + a Cloudflare tunnel during demos.
2. Production env: `TARTAL_USE_LM=false` unless DadaGP terms allow; `DELETE_AUDIO=true`; secrets in the host's secret store, never in the repo.
3. Weights: fetched on first start into a persistent volume; health check waits for models.
4. HTTPS via the host or Caddy in compose.
5. Smoke test on the live URL with the golden clip; note p50 Listen time.
6. README: what it is, architecture diagram, local setup (WSL2), commands, licences, legal note, links (demo, paper later).

### Done when
- [ ] Live URL works end to end from your phone.
- [ ] Audio deleted on the server after processing (check the volume).
- [ ] README merged.

## Licence notes
Hosted LLM: only send the user's text and parameters. Production image passes the licence guard.

## Risks and cuts
- Agent is first in the cut order: replace with three buttons ("Easier", "Harder", "No capo") calling `regenerate` directly.
- Host has too little RAM for Demucs: use `segment` small and one worker; or demo from the laptop via tunnel.

## Kickoff prompts
```
[11A] Read CLAUDE.md, docs/plan/01-interfaces.md (§3, §7) and docs/plan/stages/11-agent-deploy.md (11A).
Plan the arrangement agent: three strictly validated tools (regenerate, explain_shape, practice_plan) that
call the existing arranger, an LLM adapter with a hosted Anthropic SDK backend (manual tool loop, max 3
rounds, model from TARTAL_LLM_MODEL) and a local Ollama backend, the /chat endpoint, ChatBox UI with undo,
and tests with a fake LLM. The LLM must never write tab notes.

[11B] Read CLAUDE.md, docs/plan/02-risks-and-licences.md and docs/plan/stages/11-agent-deploy.md (11B).
Plan the deployment of the compose stack to <host>, with HTTPS, secrets from the host, weights in a volume,
TARTAL_USE_LM=false by default, and a live smoke test. Update README.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/11a-agent/`, `results/11b-deploy/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
