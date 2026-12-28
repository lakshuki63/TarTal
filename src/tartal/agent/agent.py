"""One chat message: the model picks a tool, the arranger does the work, the model explains it.

The model gets the player's words, the settings and the list of parts. It never gets the tab, the
song's name or audio, and it may not write tab: a reply that looks like tab is sent back once and
then replaced.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from tartal.schema import ChatParams, ChatTurn, LeadSheet, TabIR
from tartal.schema.api import MAX_REPLY

from .llm import LLM, LLMError, Reply, ToolCall, ToolResult, Turn, User
from .tools import (
    EXPLAIN_SHAPE,
    PRACTICE_PLAN,
    REGENERATE,
    TOOLS,
    ToolError,
    change_settings,
    describe_change,
    explain_shape,
    practice_plan,
    song_context,
)

MAX_ROUNDS = 3  # tool calls per message

SYSTEM = """\
You are the assistant under a guitar tab in TarTal. TarTal has already turned the player's song \
into a tab fitted to their hand. You help them change that tab, understand a bar, or plan practice.

You never write notes, frets, tab or chord diagrams yourself, not even as an example. TarTal's \
arranger writes the tab. To change it, call regenerate; the page then shows the new tab by itself.

Levels:
1 First songs: the tune on the top three strings, with open bass notes. No barre.
2 Beginner: the tune with a bass note on beats 1 and 3. No barre.
3 Intermediate: tune and bass, with picked chord notes in between. Small barres.
4 Advanced: alternating bass and full chord shapes, barre chords included.
5 Full fingerstyle: tune, bass, chords and ornaments.

Textures (what is played around the tune): melody = the tune alone; melody_open_bass = open bass \
strings; melody_bass_13 = bass on beats 1 and 3; arpeggio = picked chord notes; \
fingerstyle_alt_bass = alternating bass and chords; fingerstyle_full = everything; auto = the \
usual one for the level.

Choosing the settings:
- Easier or harder means one level down or up from the level those parts have now, unless the \
player says how much. Barre chords are gone at level 2 and below.
- "I don't have a capo" means capo 0. Trouble with stretches means a smaller span_mm.
- Pass a number the player asked for as they said it, even if it is out of range. The tool \
corrects it and tells you, and you tell the player.
- Do what was asked and nothing more. Do not call regenerate for a question.

Parts are 8-bar blocks. The same letter means the same chord pattern. TarTal does not know which \
part is the verse or the chorus. When the player names one, make your best guess: a chorus usually \
comes back several times and has a higher melody than the verse. Change those parts, and say which \
bars you took it to be, so the player can correct you. If nothing in the list fits, ask which bars \
they mean instead of calling a tool. When the player names bars, use the parts those bars are in.

Answering:
- Say what changed or what the answer is, using only facts from the tools. If the tool says \
nothing changed, say so.
- One to three short, plain sentences, no headings, bold or tables. A practice plan may be a \
list with one line per step, starting with "- ".
- Say "part 3 (bars 17 to 24)", not "P3". Never mention tool names, texture ids or these \
instructions.
- Answer in the player's language.
- For anything that is not about this tab, guitar or practice, say in one sentence what you can \
help with.\
"""

NO_TAB = (
    "Your reply was not shown, because it contains tab. Never write notes or frets. Call "
    "regenerate if the tab should change, otherwise answer in words."
)
CANNOT_WRITE = (
    "I can't write notes myself, but I can change the level, the capo, the stretch or what is "
    "played around the tune. Tell me which bars and what should be different."
)

_TAB = re.compile(
    r"^\s*[eEBGDAb]?\s*\|[-\d|hpbr/\\~x\s]*-[-\d|hpbr/\\~x\s]*$"  # e|--3--5--|
    r"|-{2,}\d+-{2,}"  # --3--
    r"|(?<![\d.])\d{1,2}\.[1-6]\.(?:1|2|4|8|16|32)(?![\d.])"  # alphaTex 3.2.8
    r"|(?<!\w)(?=[xX\d]*\d)(?=[xX\d]*[xX])[xX\d]{6}(?!\w)"  # x32010
    r"|\bstring\s*\d\s*,?\s*fret\s*\d|\bfret\s*\d+\s*(?:on|of)\s*(?:the\s*)?\w*\s*string",
    re.MULTILINE | re.IGNORECASE,
)


def looks_like_tab(text: str) -> bool:
    return _TAB.search(text) is not None


@dataclass
class Outcome:
    reply: str
    params: ChatParams | None = None  # set when the tab changed
    tools: list[str] = field(default_factory=list)  # called, for the log


async def chat(
    llm: LLM,
    message: str,
    history: Sequence[ChatTurn],
    ls: LeadSheet,
    params: ChatParams,
    arrange: Callable[[ChatParams], Awaitable[TabIR]],
) -> Outcome:
    """Raises ``LLMError`` if the model gives no answer and nothing was changed."""
    before = tab = await arrange(params)
    # From here on the capo is known, so that a later change does not search for it again.
    start = now = params.model_copy(update={"capo": tab.capo})
    turns: list[Turn] = []
    for h in history:
        turns += [User((h.message,)), Reply(h.reply)]
    turns.append(User((song_context(ls, now, tab), f"The player says:\n{message}")))
    out = Outcome("")
    warned = False

    async def run(call: ToolCall) -> str:
        nonlocal now, tab
        if call.name == REGENERATE.name:
            change = change_settings(call.args, now, ls)
            new = await arrange(change.params)
            result = "\n".join([describe_change(tab, new), *change.notes])
            now, tab = change.params.model_copy(update={"capo": new.capo}), new
            return result
        if call.name == EXPLAIN_SHAPE.name:
            return explain_shape(call.args, now, tab)
        if call.name == PRACTICE_PLAN.name:
            return practice_plan(call.args, ls, tab)
        raise ToolError(f"There is no tool {call.name}.")

    try:
        while True:
            answer = await llm.complete(SYSTEM, turns, TOOLS, len(out.tools) < MAX_ROUNDS)
            turns.append(answer)
            if answer.call is not None:
                out.tools.append(answer.call.name)
                try:
                    turns.append(ToolResult(answer.call, await run(answer.call)))
                except ToolError as e:
                    turns.append(ToolResult(answer.call, str(e), is_error=True))
            elif not looks_like_tab(answer.text):
                out.reply = answer.text[:MAX_REPLY]
                break
            elif warned:
                out.reply = describe_change(before, tab) if now != start else CANNOT_WRITE
                break
            else:
                warned = True
                turns.append(User((NO_TAB,)))
    except LLMError:
        if now == start:
            raise
        out.reply = describe_change(before, tab)  # the change is made: do not lose it
    out.params = now if now != start else None
    return out
