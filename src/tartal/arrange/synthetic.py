"""Synthetic long lead sheets for timing tests and benchmarks (no audio involved)."""

from __future__ import annotations

from tartal.schema import LeadSheet


def tile_leadsheet(ls: LeadSheet, minutes: float = 4.0) -> LeadSheet:
    """Repeat a lead sheet (melody, bass, chords, beats) until it lasts ``minutes``."""
    subdiv = ls.grid.subdiv
    bpb = ls.meter.beats_per_bar
    n_beats = (len(ls.beats) - 1) // bpb * bpb  # whole bars per copy
    period = (ls.beats[n_beats].t - ls.beats[0].t) / n_beats
    copy_s = n_beats * period
    copies = int(minutes * 60 / copy_s) + 1
    slots = n_beats * subdiv
    d = ls.model_dump(mode="json")
    t0 = ls.beats[0].t
    d["beats"] = [
        {"i": i, "t": t0 + i * period, "bar": i // bpb, "pos": i % bpb, "downbeat": i % bpb == 0}
        for i in range(copies * n_beats + 1)
    ]

    def shift(items: list[dict], k: int, keys: tuple[str, ...]) -> list[dict]:
        out = []
        for it in items:
            if it["slot"] >= slots:
                continue
            it = dict(it, slot=it["slot"] + k * slots)
            for key in keys:
                it[key] = it[key] + k * copy_s
            out.append(it)
        return out

    mel = [n for k in range(copies) for n in shift(d["melody"]["notes"], k, ("onset", "offset"))]
    for i, n in enumerate(mel):
        n["id"] = i
    d["melody"]["notes"] = mel
    d["bass"] = [b for k in range(copies) for b in shift(d["bass"], k, ("onset", "offset"))]
    d["chords"] = [c for k in range(copies) for c in shift(d["chords"], k, ("start", "end"))]
    d["grid"]["n_slots"] = copies * slots
    d["sections"] = [
        {
            "id": f"P{i + 1}",
            "label": "A",
            "start_slot": i * 8 * bpb * subdiv,
            "end_slot": min((i + 1) * 8 * bpb * subdiv, copies * slots),
        }
        for i in range((copies * slots + 8 * bpb * subdiv - 1) // (8 * bpb * subdiv))
    ]
    d["audio"]["duration_s"] = copies * copy_s
    return LeadSheet.model_validate(d)
