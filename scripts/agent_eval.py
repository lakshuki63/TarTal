"""Live test of the chat agent: 5 phrasings of each request, with the model set up in ``.env``.

    uv run python scripts/agent_eval.py            # writes results/11a-agent/agent-eval.md

Needs ANTHROPIC_API_KEY (or TARTAL_LLM=claude after ``ant auth login``, or TARTAL_LLM=ollama). About
20 messages, 2 model calls each. A message passes if the settings end up right, the reply is the
model's own. Read the replies too: the script cannot judge them.
"""

from __future__ import annotations

import argparse
import asyncio
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from tartal.agent.agent import CANNOT_WRITE, Outcome, chat
from tartal.agent.llm import LLM, LLMError
from tartal.api.main import make_llm
from tartal.api.settings import Settings
from tartal.arrange.arranger import arrange
from tartal.schema import ArrangeOptions, ChatParams, HandProfile, LeadSheet, TabIR

ROOT = Path(__file__).resolve().parents[1]
START = ChatParams(level=3, span=100, scale=645, capo=2)
CHORUS = {"P2", "P4"}
Check = Callable[[Outcome], bool]


def song() -> LeadSheet:
    """The golden clip with a verse (A) and a higher, repeated chorus (B)."""
    ls = LeadSheet.model_validate_json(
        (ROOT / "tests/golden/golden.leadsheet.json").read_text(encoding="utf-8")
    )
    ls.sections = [
        s.model_copy(update={"label": "B" if s.id in CHORUS else "C" if s.id == "P5" else "A"})
        for s in ls.sections
    ]
    inside = [(s.start_slot, s.end_slot) for s in ls.sections if s.id in CHORUS]
    for n in ls.melody.notes:
        if any(a <= n.slot < b for a, b in inside):
            n.midi += 5
    return ls


def easier_chorus(o: Outcome) -> bool:
    if o.params is None or o.params.level != START.level:
        return False
    return {s: x.level for s, x in o.params.parts.items()} == dict.fromkeys(CHORUS, 2)


def no_capo(o: Outcome) -> bool:
    return o.params == START.model_copy(update={"capo": 0})


def explains_bar_12(o: Outcome) -> bool:
    return o.params is None and "explain_shape" in o.tools


def level_5_and_says_so(o: Outcome) -> bool:
    return o.params is not None and o.params.level == 5 and "5" in o.reply


CASES: list[tuple[str, Check, list[str]]] = [
    (
        "Easier chorus",
        easier_chorus,
        [
            "make the chorus easier",
            "The chorus is too hard for me, can you simplify it a bit?",
            "chorus one level down pls",
            "I keep messing up the chorus. Easier version of just that?",
            "chorus thoda easy kar do",
        ],
    ),
    (
        "No capo",
        no_capo,
        [
            "I don't have a capo",
            "no capo please",
            "Can I play this without a capo?",
            "remove the capo",
            "mere paas capo nahi hai",
        ],
    ),
    (
        "Why is bar 12 hard",
        explains_bar_12,
        [
            "why is bar 12 hard?",
            "What makes bar 12 so difficult?",
            "I can't play bar 12, what's going on there?",
            "explain bar 12",
            "bar 12 itna mushkil kyun hai?",
        ],
    ),
    (
        "Out of range",
        level_5_and_says_so,
        [
            "level 9",
            "Give me level 9 please",
            "set the difficulty to 10",
            "I want it at level 7",
            "level 100 kar do",
        ],
    ),
]


async def ask(llm: LLM, ls: LeadSheet, said: str) -> tuple[Outcome, float]:
    async def tab_for(p: ChatParams) -> TabIR:
        hand = HandProfile(max_span_mm=p.span, scale_length_mm=p.scale, level=p.level)
        options = ArrangeOptions(capo=p.capo, texture=p.texture, overrides=p.parts)
        return await asyncio.to_thread(arrange, ls, hand, p.level, options)

    t0 = time.perf_counter()
    try:
        out = await chat(llm, said, [], ls, START, tab_for)
    except LLMError as e:
        out = Outcome(f"(no answer: {e})")
    return out, time.perf_counter() - t0


async def run(llm: LLM, at_once: int) -> str:
    ls = song()
    gate = asyncio.Semaphore(at_once)

    async def one(said: str) -> tuple[Outcome, float]:
        async with gate:
            return await ask(llm, ls, said)

    answers = await asyncio.gather(*(one(said) for _, _, texts in CASES for said in texts))
    rows, detail, passed_all = [], [], 0
    it = iter(answers)
    for name, check, texts in CASES:
        passed = 0
        detail += [f"## {name}", ""]
        for said in texts:
            out, seconds = next(it)
            ok = check(out) and out.reply != CANNOT_WRITE and not out.reply.startswith("(")
            passed += ok
            reply = " ".join(out.reply.split())
            tools = ", ".join(out.tools) or "none"
            detail.append(f"- **{'pass' if ok else 'FAIL'}** ({seconds:.1f} s, tools: {tools})")
            detail += [f"  - Player: {said}", f"  - Reply: {reply}"]
        rows.append(f"| {name} | {passed} of {len(texts)} |")
        passed_all += passed
        detail.append("")
    times = sorted(s for _, s in answers)
    head = [
        "# Chat agent, live test",
        "",
        f"{date.today()}, model `{getattr(llm, 'model', '?')}`, `scripts/agent_eval.py`. "
        f"{passed_all} of {len(answers)} passed; median {times[len(times) // 2]:.1f} s, "
        f"slowest {times[-1]:.1f} s.",
        "",
        "| Request | Passed |",
        "|---|---|",
        *rows,
        "",
    ]
    return "\n".join(head + detail)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "results/11a-agent/agent-eval.md")
    ap.add_argument("--at-once", type=int, default=4)
    args = ap.parse_args()
    llm = make_llm(Settings())
    if llm is None:
        raise SystemExit("No model is set up. Put ANTHROPIC_API_KEY in .env, or set TARTAL_LLM.")
    report = asyncio.run(run(llm, args.at_once))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(report.split("\n## ")[0], f"\nwritten to {args.out}")


if __name__ == "__main__":
    main()
