"""Provider adapters against a fake HTTP server: request shape, tool calls, failures."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import anthropic
import anyio
import httpx2
import pytest

from tartal.agent.llm import ClaudeLLM, LLMError, OllamaLLM, Reply, ToolCall, ToolResult, User
from tartal.agent.tools import TOOLS

ARGS = {"bar": 12}


def ask(llm, turns, may_call=True) -> Reply:
    async def go() -> Reply:
        return await llm.complete("system", turns, TOOLS, may_call)

    return anyio.run(go)


def claude(handler: Callable[[httpx2.Request], httpx2.Response]) -> ClaudeLLM:
    http = anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    client = anthropic.AsyncAnthropic(api_key="test", http_client=http, max_retries=0)
    return ClaudeLLM("claude-opus-5-5", client)


def message(stop: str, *content: dict[str, Any]) -> httpx2.Response:
    body = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
        "content": list(content), "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }  # fmt: skip
    return httpx2.Response(200, json=body)


THINKING = {"type": "thinking", "thinking": "", "signature": "sig"}
USE = {"type": "tool_use", "id": "toolu_1", "name": "explain_shape", "input": ARGS}


def test_claude_round_trip() -> None:
    sent: list[dict[str, Any]] = []
    answers = [
        message("tool_use", THINKING, USE),
        message("end_turn", THINKING, {"type": "text", "text": "A wide stretch."}),
    ]

    def handler(r: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(r.content))
        return answers[len(sent) - 1]

    llm = claude(handler)
    turns: list = [User(("song", "why is bar 12 hard?"))]
    first = ask(llm, turns)
    assert first.call == ToolCall("toolu_1", "explain_shape", ARGS)
    turns += [first, ToolResult(first.call, "facts")]
    assert ask(llm, turns, may_call=False).text == "A wide stretch."

    a, b = sent
    assert a["model"] == "claude-opus-5-5" and a["output_config"] == {"effort": "low"}
    assert all(t["strict"] for t in a["tools"])
    assert a["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    assert b["tool_choice"] == {"type": "none"}
    assert b["messages"][0] == a["messages"][0]
    # the thinking block goes back unchanged, or the API refuses the request
    assert b["messages"][1]["content"][0] == THINKING
    assert b["messages"][2]["content"][0]["tool_use_id"] == "toolu_1"


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_claude_partial_answers_are_not_used(stop) -> None:
    with pytest.raises(LLMError, match=stop):
        ask(claude(lambda _: message(stop, USE)), [User(("hi",))])


def test_claude_errors_carry_no_details() -> None:
    def limited(_: httpx2.Request) -> httpx2.Response:
        body = {"type": "error", "error": {"type": "rate_limit_error", "message": "secret"}}
        return httpx2.Response(429, json=body)

    def down(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("secret")

    for handler in (limited, down):
        with pytest.raises(LLMError) as e:
            ask(claude(handler), [User(("hi",))])
        assert "secret" not in str(e.value)


def ollama(handler: Callable[[httpx2.Request], httpx2.Response]) -> OllamaLLM:
    http = httpx2.AsyncClient(base_url="http://ollama", transport=httpx2.MockTransport(handler))
    return OllamaLLM("qwen3:4b", http)


def test_ollama_round_trip() -> None:
    sent: list[dict[str, Any]] = []
    call = {"function": {"name": "explain_shape", "arguments": ARGS}}

    def handler(r: httpx2.Request) -> httpx2.Response:
        assert r.url.path == "/api/chat"
        sent.append(json.loads(r.content))
        m = {"role": "assistant", "content": ""} | (
            {"tool_calls": [call]} if len(sent) == 1 else {}
        )
        return httpx2.Response(200, json={"message": m if len(sent) == 1 else {"content": "Wide."}})

    llm = ollama(handler)
    turns: list = [User(("why is bar 12 hard?",))]
    first = ask(llm, turns)
    assert first.call is not None and first.call.args == ARGS
    turns += [first, ToolResult(first.call, "no such bar", is_error=True)]
    assert ask(llm, turns, may_call=False).text == "Wide."
    assert "tools" in sent[0] and "tools" not in sent[1]
    assert sent[1]["messages"][2]["tool_calls"] == [call]
    assert sent[1]["messages"][3] == {
        "role": "tool", "tool_name": "explain_shape", "content": "Error: no such bar"
    }  # fmt: skip


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(404, json={"error": "model not found"}),
        httpx2.Response(200, text="not json"),
        httpx2.Response(200, json={"message": {"content": ""}}),
        httpx2.Response(200, json={"message": {"tool_calls": [{"function": {"arguments": "{"}}]}}),
    ],
)
def test_ollama_failures(response) -> None:
    with pytest.raises(LLMError):
        ask(ollama(lambda _: response), [User(("hi",))])
