"""The real API on port 8000 without models, GPU, Redis or a worker, for work on the web app.

    uv run python scripts/demo_backend.py [--minutes 0.8] [--seconds 6] [--port 8000] [--real-chat]

Uploads, limits, tokens, arranging and exports are the real code; only Listen is replaced: whatever
is uploaded, after ``--seconds`` of progress the "song" is Ode to Joy (public domain) with chords
and bass. The chat is a stand-in too: it knows a few phrases ("make part 2 easier", "no capo", "why
is bar 3 hard", "plan") and costs nothing; ``--real-chat`` uses the model from ``.env``. State is in
memory and a temporary folder. Used by the web app's Playwright test.
"""

from __future__ import annotations

import argparse
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import fakeredis
import uvicorn

from tartal.agent.llm import Reply, ToolCall, ToolResult
from tartal.api import tasks
from tartal.api.jobs import JobStore
from tartal.api.main import create_app, make_llm
from tartal.api.settings import Settings
from tartal.api.storage import Storage
from tartal.arrange.synthetic import tile_leadsheet
from tartal.listen.audio import sha256_file
from tartal.listen.pipeline import ListenResult
from tartal.schema import LeadSheet

BEAT_S = 0.6
SLOTS = 4  # per beat
E, F, G, D, C = 64, 65, 67, 62, 60
_LINE = [(note, 4) for note in (E, E, F, G, G, F, E, D, C, C, D, E)]
TUNE = [*_LINE, (E, 6), (D, 2), (D, 8), *_LINE, (D, 6), (C, 2), (C, 8)]
# one per bar: (label, root pitch class, pitch classes, bass note)
_C, _G = ("C:maj", 0, [0, 4, 7], 48), ("G:maj", 7, [7, 11, 2], 43)
_AM, _F = ("A:min", 9, [9, 0, 4], 45), ("F:maj", 5, [5, 9, 0], 41)
CHORDS = [_C, _G, _AM, _G, _C, _F, _G, _C]
STEPS = {"separate": 0.05, "beats": 0.35, "melody": 0.45, "chroma": 0.6, "chords": 0.68,
         "bass": 0.8, "assemble": 0.9}  # fmt: skip


def demo_song(minutes: float) -> LeadSheet:
    """Eight bars of 4/4, repeated until they last ``minutes``."""

    def span(slot: int, dur: int, a: str, b: str) -> dict[str, float]:
        return {a: slot * BEAT_S / SLOTS, b: (slot + dur) * BEAT_S / SLOTS, "slot": slot}

    notes: list[dict[str, Any]] = []
    slot = 0
    for midi, dur in TUNE:
        note = span(slot, dur, "onset", "offset")
        notes.append({"id": len(notes), **note, "dur_slots": dur, "midi": midi, "conf": 0.9})
        slot += dur
    chords, bass = [], []
    for bar, (label, root, pcs, low) in enumerate(CHORDS):
        at = bar * 4 * SLOTS
        chords.append(
            {**span(at, 16, "start", "end"), "dur_slots": 16, "label": label, "root_pc": root,
             "quality": label.split(":")[1], "bass_pc": root, "pcs": pcs, "confidence": 0.8}
        )  # fmt: skip
        bass.append({**span(at, 16, "onset", "offset"), "midi": low, "conf": 0.8})
    song = LeadSheet.model_validate(
        {
            "audio": {"sha256": "demo", "duration_s": 32 * BEAT_S, "sr": 44100},
            "provenance": {"created_at": "2026-12-28T00:00:00Z", "models": {}},
            "meter": {"beats_per_bar": 4},
            "tempo_bpm": 60 / BEAT_S,
            "beats": [
                {"i": i, "t": i * BEAT_S, "bar": i // 4, "pos": i % 4, "downbeat": i % 4 == 0}
                for i in range(33)
            ],
            "grid": {"subdiv": SLOTS, "n_slots": 32 * SLOTS},
            "melody": {"notes": notes},
            "bass": bass,
            "chords": chords,
            "sections": [{"id": "P1", "label": "A", "start_slot": 0, "end_slot": 32 * SLOTS}],
        }
    )
    return tile_leadsheet(song, minutes)


def fake_listen(minutes: float, seconds: float) -> Any:
    def listen(path: Path, *, on_progress: Any, cache_root: Path, **_: Any) -> ListenResult:
        song = demo_song(minutes)
        song.audio.sha256 = sha256_file(path)
        for step, share in STEPS.items():
            on_progress(step, share)
            time.sleep(seconds / len(STEPS))
        return ListenResult(song, cache_root / "demo.json", [])

    return listen


class DemoLLM:
    """Keywords instead of a model. Real tools, real results."""

    async def complete(self, system: str, turns: Any, tools: Any, may_call: bool) -> Reply:
        if isinstance(turns[-1], ToolResult):
            return Reply(turns[-1].content)
        context, said = turns[-1].parts
        said = said.lower()
        now = int(re.search(r"level (\d)", context)[1])  # type: ignore[index]
        part = re.search(r"part (\d+)", said)
        change = {"sections": [f"P{part[1]}"] if part else None}
        if "easier" in said or "harder" in said:
            change["level"] = now + (1 if "harder" in said else -1)
        elif "capo" in said:
            change["capo"] = 0
        elif bar := re.search(r"bar (\d+)", said):
            return Reply(call=ToolCall("1", "explain_shape", {"bar": int(bar[1])}))
        elif "plan" in said:
            return Reply(call=ToolCall("1", "practice_plan", {"days": 7}))
        else:
            return Reply("This is the demo assistant. Try: make part 2 easier.")
        return Reply(call=ToolCall("1", "regenerate", change))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--minutes", type=float, default=0.8, help="length of the demo song")
    ap.add_argument("--seconds", type=float, default=6, help="how long the fake analysis takes")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--real-chat", action="store_true", help="use the model set up in .env")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(_env_file=None, rate_limit="off", api_dir=Path(tmp))  # type: ignore[call-arg]
        store = JobStore(fakeredis.FakeRedis(decode_responses=True), settings.job_ttl_s)
        store.redis.set("tartal:worker", 1)  # health: a worker with its models is here
        storage = Storage(settings.api_dir)
        tasks.listen = fake_listen(args.minutes, args.seconds)  # type: ignore[attr-defined]
        worker = ThreadPoolExecutor(max_workers=1)  # one song at a time, like the real worker
        app = create_app(
            settings,
            store,
            lambda job: worker.submit(tasks.run_job, job, store, storage, settings),
            make_llm(Settings()) if args.real_chat else DemoLLM(),
        )
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
