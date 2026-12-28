"""POST /chat with a scripted model: the spec's requests, limits, privacy."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tartal.agent.llm import LLMError, Reply, ToolCall
from tartal.api.main import create_app, make_llm
from tartal.api.settings import Settings
from tartal.schema import ChatReply

PARAMS = {"level": 3, "span": 100, "scale": 645, "capo": 2, "texture": "auto", "parts": {}}


class FakeLLM:
    """Picks the tool a model should pick for the spec's three requests."""

    def __init__(self) -> None:
        self.seen: list[str] = []
        self.down = False

    async def complete(self, system, turns, tools, may_call):
        self.seen.append(repr(turns))
        if self.down:
            raise LLMError("RateLimitError 429")
        said = turns[-1].parts[-1] if hasattr(turns[-1], "parts") else None
        if said is None:
            return Reply(f"Result: {turns[-1].content}")
        if "chorus" in said:
            args = {"sections": ["P2", "P4"], "level": 2}
        elif "level 9" in said:
            args = {"level": 9}
        elif "capo" in said:
            args = {"capo": 0}
        elif "bar 12" in said:
            return Reply(call=ToolCall("1", "explain_shape", {"bar": 12}))
        else:
            return Reply("Hello.")
        return Reply(call=ToolCall("1", "regenerate", args))


@pytest.fixture
def chat_api(make_api):
    def make(**kw):
        api = make_api(**kw)
        api.llm = FakeLLM()
        app = create_app(api.settings, api.store, api.queue.append, api.llm)
        api.client = TestClient(app, raise_server_exceptions=False)
        return api

    return make


def say(api, job_id, message, params=None, **kw):
    body = {"message": message, "current_params": PARAMS | (params or {})} | kw
    return api.client.post(f"/api/jobs/{job_id}/chat", json=body)


def test_easier_chorus(chat_api):
    api = chat_api()
    job = api.ready()
    r = ChatReply.model_validate(say(api, job, "make the chorus easier").json())
    assert r.new_params is not None and r.new_params.level == 3
    assert {s: o.level for s, o in r.new_params.parts.items()} == {"P2": 2, "P4": 2}
    # the page's own request for these settings gives the same tab
    q = {"level": 3, "span": 100, "scale": 645, "capo": 2, "parts": "P2:2:,P4:2:"}
    got = api.client.get(f"/api/jobs/{job}/tab", params=q).json()
    assert got["alphatex"] == r.alphatex
    plain = api.client.get(f"/api/jobs/{job}/tab", params=q | {"parts": ""}).json()
    assert plain["alphatex"] != r.alphatex


def test_no_capo(chat_api):
    api = chat_api()
    r = ChatReply.model_validate(say(api, api.ready(), "I don't have a capo").json())
    assert r.new_params is not None and r.new_params.capo == 0
    assert r.tab is not None and r.tab.capo == 0 and "Capo: 2 before, 0 now" in r.reply


def test_why_is_bar_12_hard(chat_api):
    api = chat_api()
    r = ChatReply.model_validate(say(api, api.ready(), "why is bar 12 hard?").json())
    assert "Bar 12, part 2" in r.reply
    assert r.new_params is None and r.tab is None and r.alphatex is None


def test_level_9_is_clamped_and_explained(chat_api):
    api = chat_api()
    r = say(api, api.ready(), "give me level 9").json()
    assert r["new_params"]["level"] == 5 and "level 9 does not exist" in r["reply"]


def test_model_gets_no_file_name_and_no_notes(chat_api, capsys):
    api = chat_api()
    say(api, api.ready(), "make the chorus easier, my email is a@b.c")
    assert "secret song" not in "".join(api.llm.seen)
    assert "\\tempo" not in "".join(api.llm.seen)
    logs = capsys.readouterr().out
    assert '"tools": ["regenerate"]' in logs and "a@b.c" not in logs


@pytest.mark.parametrize(
    "body",
    [
        {"message": ""},
        {"message": "x" * 501},
        {"current_params": PARAMS | {"level": 9}},
        {"current_params": PARAMS | {"span": 10}},
        {"history": [{"message": "a", "reply": "b"}] * 7},
        {"notes": "3.2.8"},
    ],
)
def test_bad_requests(chat_api, body):
    api = chat_api()
    r = say(api, api.ready(), **({"message": "hi"} | body)) if "current_params" not in body else (
        api.client.post(f"/api/jobs/{api.ready()}/chat", json={"message": "hi"} | body)
    )  # fmt: skip
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_PARAMS"
    assert api.llm.seen == []


def test_unknown_part(chat_api):
    api = chat_api()
    r = say(api, api.ready(), "hi", {"parts": {"P99": {"level": 1}}})
    assert r.json()["error"]["code"] == "INVALID_PARAMS"


@pytest.mark.parametrize("parts", ["P1", "P1:9:", "P1:2:strum", "P99:1:", "P1:x:"])
def test_bad_parts_query(api, parts):
    r = api.client.get(f"/api/jobs/{api.ready()}/tab", params={"capo": 0, "parts": parts})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_PARAMS"


def test_rate_limit_is_per_song(chat_api):
    api = chat_api(chat_rate_limit="2/day")
    a, b = api.ready(), api.ready()
    assert [say(api, a, "hi").status_code for _ in range(3)] == [200, 200, 429]
    assert say(api, b, "hi").status_code == 200


def test_owner_only_and_only_when_ready(chat_api):
    api = chat_api()
    job = api.upload().json()["job_id"]
    assert say(api, job, "hi").json()["error"]["code"] == "NOT_READY"
    api.work()
    api.client.cookies.clear()
    assert say(api, job, "hi").status_code == 403


def test_model_down(chat_api):
    api = chat_api()
    api.llm.down = True
    r = say(api, api.ready(), "hi")
    assert r.status_code == 503 and r.json()["error"]["code"] == "CHAT_UNAVAILABLE"
    assert "429" not in r.text


def test_off_without_a_key(api, chat_api):
    assert api.client.get("/api/health").json()["chat"] is False
    assert say(api, api.ready(), "hi").json()["error"]["code"] == "CHAT_UNAVAILABLE"
    assert chat_api().client.get("/api/health").json()["chat"] is True


def test_local_model_waits_for_listen(chat_api):
    api = chat_api(llm="ollama")
    job = api.ready()
    other = api.upload(name="b.wav", beats_per_bar="3").json()["job_id"]
    api.store.running(other, "separate", 0.1)
    assert "being analysed" in say(api, job, "hi").json()["error"]["message"]
    api.store.done(other)
    assert say(api, job, "hi").status_code == 200


def test_which_model(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def made(**kw):
        return make_llm(Settings(_env_file=None, **kw))

    assert made() is None and made(anthropic_api_key="") is None
    assert made(anthropic_api_key="k", llm="off") is None
    assert made(anthropic_api_key="k").model == "claude-opus-5-5"
    assert made(anthropic_api_key="k", llm_model="claude-haiku-5-5").model == "claude-haiku-5-5"
    assert made(llm="ollama", llm_model="x").model == "x"
