"""Language models behind one interface: ``complete(system, turns, tools, may_call) -> Reply``.

- ``ClaudeLLM``: hosted, through the Anthropic SDK. Thinking blocks must go back unchanged, so a
  ``Reply`` keeps the provider's own content in ``raw``.
- ``OllamaLLM``: a small local model for development, free. It shares the GPU with Listen, so the
  API only uses it while no song is being analysed.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import anthropic
import httpx2

from .tools import Tool

MAX_TOKENS = 8000  # thinking included; replies themselves are a few sentences
TIMEOUT_S = 45.0
LOCAL_TIMEOUT_S = 120.0  # the first call also loads the model


class LLMError(Exception):
    """No usable answer: unreachable, over a limit, refused or cut off."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class User:
    parts: tuple[str, ...]


@dataclass(frozen=True)
class Reply:
    """Text or one tool call."""

    text: str = ""
    call: ToolCall | None = None
    raw: Any = None


@dataclass(frozen=True)
class ToolResult:
    call: ToolCall
    content: str
    is_error: bool = False


Turn = User | Reply | ToolResult


class LLM(Protocol):
    async def complete(
        self, system: str, turns: Sequence[Turn], tools: Sequence[Tool], may_call: bool
    ) -> Reply: ...


class ClaudeLLM:
    def __init__(self, model: str, client: anthropic.AsyncAnthropic) -> None:
        self.model, self.client = model, client

    async def complete(
        self, system: str, turns: Sequence[Turn], tools: Sequence[Tool], may_call: bool
    ) -> Reply:
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": "low"},
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "tools": [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.schema,
                    "strict": True,
                }
                for t in tools
            ],
            "tool_choice": {"type": "auto", "disable_parallel_tool_use": True}
            if may_call
            else {"type": "none"},
            "messages": [self._message(t) for t in turns],
        }
        try:
            answer = await self.client.messages.create(**request)
        except anthropic.APIStatusError as e:
            raise LLMError(f"{type(e).__name__} {e.status_code}") from e
        except anthropic.AnthropicError as e:  # connection, timeout, no credentials
            raise LLMError(type(e).__name__) from e
        text = "\n".join(b.text for b in answer.content if b.type == "text").strip()
        if answer.stop_reason == "tool_use":
            use = next(b for b in answer.content if b.type == "tool_use")
            return Reply(text, ToolCall(use.id, use.name, dict(use.input)), answer.content)
        # Anything else (refusal, max_tokens, ...) may hold half an answer or half a tool call.
        if answer.stop_reason != "end_turn" or not text:
            raise LLMError(f"stopped: {answer.stop_reason}")
        return Reply(text, raw=answer.content)

    @staticmethod
    def _message(turn: Turn) -> dict[str, Any]:
        if isinstance(turn, User):
            return {"role": "user", "content": [{"type": "text", "text": p} for p in turn.parts]}
        if isinstance(turn, Reply):
            return {"role": "assistant", "content": turn.text if turn.raw is None else turn.raw}
        result = {
            "type": "tool_result",
            "tool_use_id": turn.call.id,
            "content": turn.content,
            "is_error": turn.is_error,
        }
        return {"role": "user", "content": [result]}


class OllamaLLM:
    """https://docs.ollama.com/api/chat"""

    def __init__(self, model: str, client: httpx2.AsyncClient) -> None:
        self.model, self.client = model, client

    async def complete(
        self, system: str, turns: Sequence[Turn], tools: Sequence[Tool], may_call: bool
    ) -> Reply:
        body: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "messages": [{"role": "system", "content": system}, *map(self._message, turns)],
        }
        if may_call:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.schema,
                    },
                }
                for t in tools
            ]
        try:
            r = await self.client.post("/api/chat", json=body)
            r.raise_for_status()
            message = r.json()["message"]
            text = str(message.get("content") or "").strip()
            calls = message.get("tool_calls") or []
            if calls and may_call:
                f = calls[0]["function"]
                args = f.get("arguments") or {}
                args = json.loads(args) if isinstance(args, str) else dict(args)
                return Reply(text, ToolCall("", f["name"], args))
        except (httpx2.HTTPError, ValueError, KeyError, TypeError) as e:
            raise LLMError(type(e).__name__) from e
        if not text:
            raise LLMError("empty answer")
        return Reply(text)

    @staticmethod
    def _message(turn: Turn) -> dict[str, Any]:
        if isinstance(turn, User):
            return {"role": "user", "content": "\n\n".join(turn.parts)}
        if isinstance(turn, ToolResult):
            content = f"Error: {turn.content}" if turn.is_error else turn.content
            return {"role": "tool", "tool_name": turn.call.name, "content": content}
        out: dict[str, Any] = {"role": "assistant", "content": turn.text}
        if turn.call:
            f = {"name": turn.call.name, "arguments": turn.call.args}
            out["tool_calls"] = [{"function": f}]
        return out


def claude(model: str, api_key: str | None) -> ClaudeLLM:
    """``api_key`` None: whatever the SDK finds, such as an ``ant auth login`` profile."""
    client = anthropic.AsyncAnthropic(api_key=api_key, timeout=TIMEOUT_S, max_retries=1)
    return ClaudeLLM(model, client)


def ollama(model: str, url: str) -> OllamaLLM:
    return OllamaLLM(model, httpx2.AsyncClient(base_url=url, timeout=LOCAL_TIMEOUT_S))
