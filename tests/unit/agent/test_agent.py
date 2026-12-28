"""The loop, with a scripted model."""

from __future__ import annotations

import anyio
import pytest

from tartal.agent.agent import CANNOT_WRITE, MAX_ROUNDS, chat, looks_like_tab
from tartal.agent.llm import LLMError, Reply, ToolCall, ToolResult
from tartal.schema import ChatTurn, SectionOverride

EASIER = Reply(call=ToolCall("1", "regenerate", {"sections": ["P2"], "level": 2}))


class Scripted:
    """Answers from a list; an exception in it is raised."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.asked: list[tuple[list, bool]] = []

    async def complete(self, system, turns, tools, may_call):
        self.asked.append((list(turns), may_call))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def run(ls, params, tab_for):
    def run(llm, message="hello", history=()):
        arranged = []

        async def arrange(p):
            arranged.append(p)
            return tab_for(ls, p)

        async def go():
            return await chat(llm, message, history, ls, params, arrange)

        return anyio.run(go), arranged

    return run


def test_change_then_explain(run, params) -> None:
    llm = Scripted(EASIER, Reply("Bars 9 to 16 are easier now."))
    out, _ = run(llm, "make the chorus easier")
    assert out.reply == "Bars 9 to 16 are easier now."
    assert out.params is not None and out.params.parts == {"P2": SectionOverride(level=2)}
    result = llm.asked[1][0][-1]
    assert isinstance(result, ToolResult) and result.content.startswith("Bars changed: ")


def test_question_changes_nothing(run, params) -> None:
    llm = Scripted(Reply(call=ToolCall("1", "explain_shape", {"bar": 12})), Reply("Wide stretch."))
    out, arranged = run(llm)
    assert out.params is None and out.tools == ["explain_shape"] and len(arranged) == 1


def test_auto_capo_is_searched_once(run, params) -> None:
    params.capo = "auto"
    out, arranged = run(Scripted(EASIER, Reply("Done.")))
    assert arranged[0].capo == "auto" and isinstance(arranged[1].capo, int)
    assert out.params is not None and out.params.capo == arranged[1].capo
    # finding the capo is not a change
    params.capo = "auto"
    assert run(Scripted(Reply("Hi.")))[0].params is None


def test_bad_call_goes_back_to_the_model(run, params) -> None:
    bad = Reply(call=ToolCall("1", "regenerate", {"sections": ["chorus"], "level": 2}))
    unknown = Reply(call=ToolCall("2", "write_tab", {}))
    llm = Scripted(bad, unknown, EASIER, Reply("Done."))
    out, _ = run(llm)
    assert [t.is_error for t in llm.asked[-1][0] if isinstance(t, ToolResult)] == [
        True,
        True,
        False,
    ]
    assert out.params is not None


def test_at_most_three_tool_rounds(run, params) -> None:
    llm = Scripted(*[EASIER] * MAX_ROUNDS, Reply("Done."))
    run(llm)
    assert [may for _, may in llm.asked] == [True] * MAX_ROUNDS + [False]


TAB = "Try this:\ne|--3--5--|\nB|--0-----|"


def test_tab_in_a_reply_is_sent_back_then_dropped(run, params) -> None:
    out, _ = run(Scripted(Reply(TAB), EASIER, Reply("Done.")))
    assert out.reply == "Done." and out.params is not None
    out, _ = run(Scripted(Reply(TAB), Reply(TAB)))
    assert out.reply == CANNOT_WRITE and out.params is None


@pytest.mark.parametrize(
    "text",
    [TAB, "play 3.2.8 then 0.1.4", "use x32010", "string 2, fret 3", "fret 3 on the B string"],
)
def test_tab_is_recognised(text) -> None:
    assert looks_like_tab(text)


@pytest.mark.parametrize(
    "text",
    [
        "Part 3 (bars 17 to 24) is level 2 now, with an 82 mm stretch.",
        "Put the capo on fret 2. The tempo is 127.66 bpm.",
        "- Days 1-3: bars 9-16 at 50%\n- Day 4: the whole song",
        "Bars 9-16, 25-32 and 100000 thanks!",
        "Your hand is near fret 5 on beat 2.5.",
    ],
)
def test_words_are_not_tab(text) -> None:
    assert not looks_like_tab(text)


def test_model_failure(run, params) -> None:
    with pytest.raises(LLMError):
        run(Scripted(LLMError("down")))
    out, _ = run(Scripted(EASIER, LLMError("down")))  # the change is kept
    assert out.params is not None and out.reply.startswith("Bars changed")


def test_history_comes_first(run, params) -> None:
    llm = Scripted(Reply("Bars 9 to 16."))
    run(llm, "which ones?", [ChatTurn(message="easier chorus", reply="Done.")])
    turns = llm.asked[0][0]
    assert turns[0].parts == ("easier chorus",) and turns[1].text == "Done."
    assert turns[2].parts[-1].endswith("which ones?")
