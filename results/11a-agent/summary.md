# Stage 11a · Chat agent

- Date: 2026-12-28 · Built on the web app branch (`d977b6e`, PR 13), which was not merged yet
- Status: Done-when 2/3. **Open: the live test with the hosted model.** There was no API key here, so
  no real model has answered yet

## What was built

- `src/tartal/agent/`: three tools (`regenerate`, `explain_shape`, `practice_plan`) as pure functions;
  adapters for Claude (Anthropic SDK) and Ollama; the loop, at most 3 tool calls per message.
- `POST /api/jobs/{id}/chat`, limited to 20 messages per song per hour and 500 characters each.
- `ChatBox` on the song page, with what changed and Undo. Hidden when no model is set up.
- The arranger can now give single parts their own level or texture (`ArrangeOptions.overrides`,
  `parts` in the `/tab` and `/export` query). The other parts keep exactly their notes.
- `scripts/agent_eval.py`: the live test, 4 requests in 5 phrasings each.

## What was run

```
uv run pytest                 1174 passed, 2 skipped (GPU and slow tests not run)
cd web && pnpm typecheck && pnpm lint && pnpm test && pnpm e2e      12 unit, 10 of 10 browser tests
```

## Done when

| Item | Result |
|---|---|
| Fake-LLM tests: easier chorus, no capo, why is bar 12 hard | Pass (`tests/api/test_chat.py`) |
| Live test, 5 phrasings each, in `agent-eval.md` | Not run: needs `ANTHROPIC_API_KEY`, then `uv run python scripts/agent_eval.py` |
| "Level 9" is clamped and explained | Pass with a fake model: level 5 is used and the model is told to say so |

## Worth knowing

1. **"The chorus" is a guess.** The analysis only knows 8-bar parts and which share a chord pattern.
   The model sees that and how high the melody is, picks the likeliest parts and says which bars it took.
2. A level for the whole song, from the chat or the level picker, replaces the level of single parts.
3. Reloading the page forgets the chat, single-part settings and the capo.
4. The rate limit is per song. Set a spending limit in the Claude Console before a public demo (11b).
5. `uv.lock` was extended without a full re-resolve, because two package hosts were blocked here. Seven
   packages were added and no version changed; CI's `uv sync --locked` checks it.

## Differences from the spec

- `overrides` / `parts`: the existing `sections` option leaves the other parts empty, so it could not
  make only the chorus easier.
- `new_params` always holds a fixed capo, so that a later change does not search for it again.
- Up to six earlier messages are sent along by the page, so "even easier" works. The server keeps none.
- The practice plan groups parts by chord pattern.

## Next steps

- Run the live test and read its replies.
- Stage 11b: deploy, with the key in the host's secret store.
