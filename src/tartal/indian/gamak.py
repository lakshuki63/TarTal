"""Gamak segmentation: a vocal f0 track -> notes with slide / vibrato / bend / grace. Pure numpy.

Replaces the generic note segmentation (``listen/notes.py``) when Indian mode is on. Pitch is in
MIDI * 100 cents; notes are rounded on the Sa grid (``sa_offset`` = Sa's distance from A440
equal temperament), so a singer tuned 30 cents flat does not flip notes at the semitone border.

Inside each voiced run (median filter ``median_ms``):

- **steady**: ``|slope| < steady_slope`` for >= ``steady_min_ms`` with std < ``steady_max_std``
  -> a note at the nearest semitone of the Sa grid;
- between two steady parts, or at the ends of a run, the unsteady stretch is classified:
  - **oscillation** (gamak / andolan): linear-detrended pitch with >= ``vib_min_crossings`` zero
    crossings at ``vib_hz`` and a half peak-to-peak amplitude in ``vib_cents`` -> a note on the
    centre with ``vibrato``; a centre between semitones (> ``bend_off_cents`` from both) ->
    ``bend`` up from the semitone below;
  - **glide** (meend): a monotonic move of >= ``glide_min_cents`` taking ``glide_ms`` between two
    steady notes -> ``slide`` from the first to the second (the arranger keeps both on one
    string); the first note lasts until the second starts;
  - **grace**: a short (<= ``grace_max_ms``) touch of a third pitch just before a steady note ->
    ``grace`` on that note;
  - otherwise the stretch is shared between its neighbours (or, if long and alone, segmented the
    generic way).

Notes are ``listen.notes.RawNote`` with ``ornament`` set (a dict; ``listen.notes.quantise_notes``
turns it into the lead sheet's ornament, a slide's ``glide`` times into ``dur_slots``).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import numpy.typing as npt
from scipy.ndimage import median_filter

from tartal.listen.notes import RawNote, segment_notes

from .config import GamakCfg, indian_config

VERSION = "gamak-1"
_SPLIT_JUMP = 70.0  # cents: a steady stretch that drifts more than this is split (as notes.py)


def _runs(mask: npt.NDArray[np.bool_]) -> list[tuple[int, int]]:
    edges = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(
        zip(np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist(), strict=True)
    )


def _split(g: np.ndarray, jump: float) -> list[tuple[int, int]]:
    segs, start = [], 0
    for i in range(1, len(g)):
        if abs(g[i] - np.median(g[start:i])) > jump:
            segs.append((start, i))
            start = i
    segs.append((start, len(g)))
    return segs


def oscillation(g: np.ndarray, hop: float, cfg: GamakCfg) -> tuple[float, float, float] | None:
    """(centre cents, depth cents, rate Hz) if ``g`` oscillates like a gamak, else None."""
    n = len(g)
    if n < 4:
        return None
    x = np.arange(n) * hop
    slope, icept = np.polyfit(x, g, 1)
    d = g - (slope * x + icept)
    lo, hi = np.percentile(d, [5, 95])
    depth = (hi - lo) / 2.0
    if not cfg.vib_cents[0] <= depth <= cfg.vib_cents[1]:
        return None
    sig = np.sign(d[np.abs(d) > 0.15 * depth])
    crossings = int(np.count_nonzero(np.diff(sig)))
    if crossings < cfg.vib_min_crossings:
        return None
    rate = crossings / (2.0 * n * hop)
    if not cfg.vib_hz[0] <= rate <= cfg.vib_hz[1]:
        return None
    return float(np.mean(g)), float(depth), float(rate)


def _osc_note(
    a: int,
    b: int,
    centre: float,
    depth: float,
    rate: float,
    t: np.ndarray,
    hop: float,
    conf: float,
    offset: float,
    cfg: GamakCfg,
) -> RawNote:
    base = int(np.floor(centre / 100.0))
    above = centre - 100.0 * base
    orn: dict[str, Any]
    if cfg.bend_off_cents < above < 100.0 - cfg.bend_off_cents:
        midi, orn = base, {"type": "bend", "cents": round(above, 1)}
    else:
        midi = round(centre / 100.0)
        orn = {"type": "vibrato", "depth_cents": round(depth, 1), "rate_hz": round(rate, 2)}
    return RawNote(
        onset=float(t[a]),
        offset=float(t[b - 1] + hop),
        midi=midi,
        cents=round(centre + offset - 100.0 * midi, 1),
        conf=conf,
        ornament=orn,
    )


def segment_f0(
    t: npt.ArrayLike,
    f0_cents: npt.ArrayLike,
    conf: npt.ArrayLike,
    sa_offset: float = 0.0,
    cfg: GamakCfg | None = None,
) -> list[RawNote]:
    """Notes with ornaments from frame times, pitch (MIDI * 100, NaN = unvoiced) and salience."""
    cfg = cfg or indian_config().gamak
    tt = np.asarray(t, dtype=np.float64)
    cents = np.asarray(f0_cents, dtype=np.float64)
    cf = np.asarray(conf, dtype=np.float64)
    if len(tt) < 2:
        return []
    hop = float(np.median(np.diff(tt)))
    voiced = np.isfinite(cents) & (cf > cfg.voicing_threshold)
    k = max(1, round(cfg.median_ms / 1000.0 / hop)) | 1
    out: list[RawNote] = []
    for a, b in _runs(voiced):
        c = cents[a:b]
        if len(c) >= 3:
            c = median_filter(c, size=min(k, len(c) | 1), mode="nearest")
        out += _segment_run(tt[a:b], c - sa_offset, cf[a:b], hop, sa_offset, cfg)
    return _merge_same(out, hop)


def _segment_run(
    t: np.ndarray, g: np.ndarray, cf: np.ndarray, hop: float, offset: float, cfg: GamakCfg
) -> list[RawNote]:
    n = len(g)
    min_steady = max(2, round(cfg.steady_min_ms / 1000.0 / hop))
    slope = np.gradient(g) / hop if n > 1 else np.zeros(n)
    steady: list[tuple[int, int]] = []
    for a, b in _runs(np.abs(slope) < cfg.steady_slope):
        if b - a < min_steady:
            continue
        for sa, sb in _split(g[a:b], _SPLIT_JUMP):
            if sb - sa >= min_steady and np.std(g[a + sa : a + sb]) < cfg.steady_max_std:
                steady.append((a + sa, a + sb))
    if not steady:
        osc = oscillation(g, hop, cfg)
        if osc is not None:
            return [_osc_note(0, n, *osc, t, hop, float(cf.mean()), offset, cfg)]
        return _generic(t, g, cf, hop, offset, cfg)

    def note(a: int, b: int) -> RawNote:
        med = float(np.median(g[a:b]))
        midi = round(med / 100.0)
        return RawNote(
            onset=float(t[a]),
            offset=float(t[b - 1] + hop),
            midi=midi,
            cents=round(med + offset - 100.0 * midi, 1),
            conf=float(np.clip(cf[a:b].mean(), 0, 1)),
        )

    notes = [note(a, b) for a, b in steady]
    result: list[RawNote] = []
    # leading stretch
    a0 = steady[0][0]
    lead = _classify(None, notes[0], 0, a0, t, g, cf, hop, offset, cfg)
    result += lead["before"]
    notes[0] = lead["next"]
    for i in range(len(notes)):
        cur = notes[i]
        if i + 1 < len(notes):
            ga, gb = steady[i][1], steady[i + 1][0]
            res = _classify(cur, notes[i + 1], ga, gb, t, g, cf, hop, offset, cfg)
            result.append(res["prev"])
            result += res["between"]
            notes[i + 1] = res["next"]
        else:
            res = _classify(cur, None, steady[i][1], n, t, g, cf, hop, offset, cfg)
            result.append(res["prev"])
            result += res["between"]
    return result


def _classify(
    prev: RawNote | None,
    nxt: RawNote | None,
    ga: int,
    gb: int,
    t: np.ndarray,
    g: np.ndarray,
    cf: np.ndarray,
    hop: float,
    offset: float,
    cfg: GamakCfg,
) -> dict[str, Any]:
    """Decide what the unsteady frames [ga, gb) between two notes (either may be None) are."""
    res: dict[str, Any] = {"prev": prev, "next": nxt, "between": [], "before": []}
    if gb <= ga:
        return res
    seg = g[ga:gb]
    dur_ms = (gb - ga) * hop * 1000.0
    t_a, t_b = float(t[ga]), float(t[gb - 1] + hop)
    conf = float(np.clip(cf[ga:gb].mean(), 0, 1))

    osc = oscillation(seg, hop, cfg) if gb - ga >= 4 else None
    if osc is not None:
        on = _osc_note(ga, gb, *osc, t, hop, conf, offset, cfg)
        if prev is not None:
            res["prev"] = replace(prev, offset=on.onset)
        res["between" if prev is not None else "before"] = [on]
        if nxt is not None:
            res["next"] = replace(nxt, onset=on.offset)
        return res

    if prev is not None and nxt is not None and prev.midi != nxt.midi:
        edge = np.concatenate([g[max(0, ga - 1) : ga], seg, g[gb : gb + 1]])
        net = float(edge[-1] - edge[0])
        tv = float(np.abs(np.diff(edge)).sum())
        if (
            abs(net) >= cfg.glide_min_cents
            and cfg.glide_ms[0] <= dur_ms <= cfg.glide_ms[1]
            and tv <= cfg.glide_max_wiggle * abs(net)
        ):
            orn = {"type": "slide", "to_midi": nxt.midi, "glide": (t_a, t_b)}
            res["prev"] = replace(prev, offset=t_b, ornament=orn)
            res["next"] = replace(nxt, onset=t_b)
            return res

    # a long unsteady stretch (a fast run: murki, taan) keeps its notes, segmented generically
    if dur_ms >= 2 * cfg.min_note_ms:
        found = _generic(t[ga:gb], seg, cf[ga:gb], hop, offset, cfg)
        if found:
            if prev is not None:
                res["prev"] = replace(prev, offset=min(prev.offset, found[0].onset))
            if nxt is not None:
                res["next"] = replace(nxt, onset=max(nxt.onset, found[-1].offset))
            res["between" if prev is not None else "before"] = found
            return res

    if nxt is not None:
        semis = np.rint(seg / 100.0).astype(int)
        other = [m for m in semis.tolist() if m != nxt.midi and (prev is None or m != prev.midi)]
        if other:
            vals, counts = np.unique(other, return_counts=True)
            p = int(vals[np.argmax(counts)])
            run_ms = int(counts.max()) * hop * 1000.0
            if 2 * hop * 1000.0 <= run_ms <= cfg.grace_max_ms:
                res["next"] = replace(
                    nxt, ornament=nxt.ornament or {"type": "grace", "from_midi": p}
                )
                if prev is not None:
                    res["prev"] = replace(prev, offset=t_a)
                    res["next"] = replace(res["next"], onset=t_b)
                else:
                    res["next"] = replace(res["next"], onset=t_b)
                return res

    # unclassified: long and alone -> generic notes; otherwise shared by the neighbours
    if prev is None or nxt is None:
        if dur_ms >= 2 * cfg.steady_min_ms:
            res["between" if prev is not None else "before"] = _generic(
                t[ga:gb], seg, cf[ga:gb], hop, offset, cfg
            )
            return res
        if prev is not None:
            res["prev"] = replace(prev, offset=t_b)
        if nxt is not None:
            res["next"] = replace(nxt, onset=t_a)
        return res
    mid = float(t[(ga + gb) // 2])
    res["prev"] = replace(prev, offset=mid)
    res["next"] = replace(nxt, onset=mid)
    return res


def _generic(
    t: np.ndarray, g: np.ndarray, cf: np.ndarray, hop: float, offset: float, cfg: GamakCfg
) -> list[RawNote]:
    """Generic segmentation of a stretch (no ornaments), on the Sa grid."""
    hz = 440.0 * 2.0 ** ((g / 100.0 - 69.0) / 12.0)
    raw = segment_notes(hz, cf, hop, min_dur_s=cfg.min_note_ms / 1000.0, median_frames=1)
    t0 = float(t[0])
    return [
        replace(r, onset=t0 + r.onset, offset=t0 + r.offset, cents=round(r.cents + offset, 1))
        for r in raw
    ]


def _merge_same(notes: list[RawNote], hop: float) -> list[RawNote]:
    """Join touching notes of the same pitch (e.g. a steady start + its vibrato)."""
    out: list[RawNote] = []
    for n in sorted(notes, key=lambda r: r.onset):
        if out and out[-1].midi == n.midi and n.onset - out[-1].offset <= 1.5 * hop:
            p = out[-1]
            orn = _pick(p.ornament, n.ornament)
            out[-1] = replace(p, offset=max(p.offset, n.offset), ornament=orn)
        else:
            out.append(n)
    return out


def _pick(a: dict[str, Any] | None, b: dict[str, Any] | None) -> dict[str, Any] | None:
    """Ornament of a merged note: a slide (it ends the note) > bend > vibrato > grace."""
    rank = {"slide": 0, "bend": 1, "vibrato": 2, "grace": 3}
    cands = [o for o in (a, b) if o is not None]
    return min(cands, key=lambda o: rank[o["type"]]) if cands else None
