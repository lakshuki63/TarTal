"""Lead sheet + hand profile + level -> Tab IR (arranger v1: melody + optional bass).

Event cost = ``w.phys * c_phys + c_music`` (local, see ``candidates``) plus the transition
``w.move * move`` minus a small legato bonus when consecutive melody notes stay on one string.

Hand frame: the fretting hand covers ``HAND_FRAME_FRETS`` frets (one finger per fret) from its base
fret. A note inside the current frame costs no move; otherwise the hand shifts the least it can
(down: base = lowest fretted fret; up: base = min(lowest, highest - 3)) and pays the Fitts cost of
``hand.costs.c_move`` for that shift: ``max(0, MT - dt) / dt + 0.01 * D(mm)``, ``dt`` = time since
the last fretted event. Open-only and empty events keep the frame (free move time). The frame and
that time depend on the path: each candidate carries them from its best predecessor (back-pointers
from Viterbi), an approximation of the exact (candidate, frame, time) state; the Viterbi core is
exact and brute-force tested.

Melody octave: before choosing positions each phrase gets one octave (``register.py``), so the tune
does not jump octaves note by note; single notes still fall back to +-12 when needed. Leaving the
real register costs, and that cost is part of the total the capo search compares.

Levels and textures (stage 5): the level config sets limits, weights, ``min_note_s`` and the
default texture; the texture (``textures.py``) adds accompaniment options and events. Capo
``auto`` runs ``capo.search_capo`` (capo 0-7, lowest total cost).

Other versions (stage 8): ``alternatives`` runs the k-best search (``kbest.py``) with every event
outside the chosen section fixed to the default tab, so the costs of joining both neighbours count.
The default tab itself stays the whole-song Viterbi path.

One section at another level or texture (``options.overrides``, stage 11): the other sections keep
the notes they have without the override, and the changed ones are searched between them, so the
moves in and out of a changed section count.

Indian (stage 6, lead sheets from Indian-mode Listen, ``options.indian_mode`` != off): drone
events and sam come from ``events``; accompaniment is limited to the raga's pitch set; a slide
must stay on one string with both notes fretted (``SLIDE_BREAK`` otherwise), and it is written as
``slide_to`` on the first note; vibrato / bend / grace become the melody note's technique where
they can be played (bend and vibrato on a fretted note, grace on the same string in range).

Pure and deterministic: no I/O, no randomness (``options.seed`` is unused).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from tartal.eval.difficulty import difficulty as tab_difficulty
from tartal.hand.costs import MOVE_DISTANCE_COST_PER_MM
from tartal.hand.fitts import move_time
from tartal.hand.geometry import fret_pos_mm, fret_width_mm
from tartal.hand.levels import LevelConfig, level_config, texture_spec
from tartal.hand.shapes import Voicing, voicings
from tartal.schema import (
    ArrangeOptions,
    Bar,
    EventCost,
    HandProfile,
    LeadSheet,
    Shape,
    TabEvent,
    TabIR,
    TabNote,
    TabSummary,
)
from tartal.schema.profile import TEXTURE_ALIASES

from .candidates import Candidate, candidates
from .events import (
    Event,
    bar_slots,
    bar_tempos,
    beat_tempos,
    build_events,
    is_indian,
    retime,
    section_at,
    slots_to_times,
)
from .kbest import kbest_viterbi
from .register import choose_registers, split_phrases
from .textures import expand_events
from .viterbi import IntArray, viterbi

FloatArray = npt.NDArray[np.float64]
LEGATO_BONUS = 0.05
SLIDE_BREAK = 20.0  # a slide whose two notes are not fretted on one string
HAND_FRAME_FRETS = 4  # one finger per fret
_NONE = -1  # "no position" in the position arrays

__all__ = [
    "alternatives",
    "arrange",
    "arrange_with_capo",
    "frame_move",
    "resolve_texture",
]


def resolve_texture(options: ArrangeOptions, level_cfg: LevelConfig) -> str:
    """``auto`` -> the level's texture; old (schema 1.0) names -> new names."""
    name = level_cfg.texture if options.texture == "auto" else options.texture
    return TEXTURE_ALIASES.get(name, name)


def _fret_x(frets: FloatArray, L: float) -> FloatArray:
    return L * (1.0 - 2.0 ** (-np.maximum(frets, 0.0) / 12.0))


def frame_move(
    prev_base: npt.ArrayLike,
    prev_time: npt.ArrayLike,
    cur_low: npt.ArrayLike,
    cur_high: npt.ArrayLike,
    t_now: float,
    profile: HandProfile,
) -> tuple[FloatArray, IntArray]:
    """Move cost (unweighted) and new frame base for every (previous frame, candidate) pair.

    Rows: previous carried frame base (abs fret, ``-1`` = none yet) and the time of the last
    fretted event. Columns: candidate lowest / highest fretted abs fret (``-1`` = no fretted note).
    """
    pb = np.asarray(prev_base, dtype=np.int64)[:, None]
    pt = np.asarray(prev_time, dtype=np.float64)[:, None]
    lo = np.asarray(cur_low, dtype=np.int64)[None, :]
    hi = np.asarray(cur_high, dtype=np.int64)[None, :]
    fretted = lo >= 0
    inside = (lo >= pb) & (hi <= pb + HAND_FRAME_FRETS - 1)
    up = np.minimum(lo, hi - (HAND_FRAME_FRETS - 1))
    target = np.where(lo < pb, lo, up)
    new_base = np.where(~fretted | ((pb >= 0) & inside), pb, np.where(pb < 0, lo, target))
    moving = fretted & (pb >= 0) & ~inside
    cost = np.zeros(np.broadcast_shapes(pb.shape, lo.shape))
    if moving.any():
        L = profile.scale_length_mm
        tb = new_base.astype(np.float64)
        D = np.abs(_fret_x(tb, L) - _fret_x(pb.astype(np.float64), L))
        W = _fret_x(tb + 1, L) - _fret_x(tb, L)  # hand.geometry.fret_width_mm
        with np.errstate(divide="ignore", invalid="ignore"):  # W = 0 only where not moving
            mt = profile.fitts.a + profile.fitts.b * np.log2(1.0 + D / W)
        dt = np.maximum(t_now - pt, 1e-3)
        cost = np.where(moving, np.maximum(0.0, mt - dt) / dt + MOVE_DISTANCE_COST_PER_MM * D, 0.0)
    return cost, np.broadcast_to(new_base, cost.shape).astype(np.int64)


def _low_high(cands: Sequence[Candidate]) -> tuple[IntArray, IntArray]:
    lo = [_NONE if c.position is None else c.position for c in cands]
    hi = [_NONE if c.top_fret is None else c.top_fret for c in cands]
    return np.array(lo, dtype=np.int64), np.array(hi, dtype=np.int64)


def _set_registers(
    events: list[Event], ls: LeadSheet, tuning: Sequence[int], capo: int, cfg: LevelConfig
) -> tuple[list[Event], float, list[str]]:
    """Move each melody phrase to its octave; also the register cost and warnings."""
    idx = [k for k, e in enumerate(events) if e.melody_midi is not None]
    mel = [events[k] for k in idx]
    ends = slots_to_times(
        [e.melody_end or e.slot + e.dur_slots for e in mel], [b.t for b in ls.beats], ls.grid.subdiv
    )
    phrases = split_phrases([e.t_s for e in mel], ends)
    opens = [tuning[s - 1] + capo for s in cfg.melody_strings]
    midi = [e.melody_midi for e in mel if e.melody_midi is not None]
    shifts, cost = choose_registers(midi, phrases, min(opens), max(opens) + cfg.max_fret, cfg.w)
    out = list(events)
    for k, m, shift in zip(idx, midi, shifts, strict=True):
        if shift:
            out[k] = replace(events[k], melody_midi=m + shift)
    per_phrase = dict(zip(phrases, shifts, strict=True))
    warnings = []
    if len(set(per_phrase.values())) == 1 and shifts[0]:
        how = {-24: "two octaves lower", -12: "an octave lower", 12: "an octave higher"}
        warnings.append(
            f"melody played {how.get(shifts[0], 'two octaves higher')} to fit the level"
        )
    elif moved := sum(s != 0 for s in per_phrase.values()):
        warnings.append(f"{moved} of {len(per_phrase)} melody phrases moved by whole octaves")
    return out, cost, warnings


def _melody_string_array(cands: Sequence[Candidate]) -> IntArray:
    return np.array([c.melody[0] if c.melody else 0 for c in cands], dtype=np.int64)


def arrange(
    ls: LeadSheet,
    profile: HandProfile,
    level: int,
    options: ArrangeOptions | None = None,
    cfg: LevelConfig | None = None,
) -> TabIR:
    """Arrange the lead sheet for this hand and level; capo ``auto`` searches capo 0-7.

    ``cfg`` replaces the level's preset (as in ``arrange_with_capo``).
    """
    options = options or ArrangeOptions()
    if options.capo == "auto":
        from .capo import search_capo

        return search_capo(ls, profile, level, options, cfg=cfg)[1]
    return arrange_with_capo(ls, profile, level, options, int(options.capo), cfg)


def _voicing_table(
    ev: Event, profile: HandProfile, cfg: LevelConfig, capo: int, memo: dict
) -> dict[int, Sequence[Voicing]]:
    """Voicings of the event's chord for each melody pitch it may take (exact or +-12)."""
    if ev.drone or ev.melody_midi is None or ev.root_pc is None or ev.root_pc not in ev.chord_pcs:
        return {}
    if not cfg.bass_allowed(ev.beat_pos):
        return {}
    out: dict[int, Sequence[Voicing]] = {}
    for m in (ev.melody_midi, ev.melody_midi + 12, ev.melody_midi - 12):
        key = (ev.chord_pcs, ev.root_pc, m)
        if key not in memo:
            memo[key] = voicings(
                ev.chord_pcs, ev.root_pc, m, profile.tuning, capo, cfg, profile=profile
            )
        out[m] = memo[key]
    return out


def arrange_with_capo(
    ls: LeadSheet,
    profile: HandProfile,
    level: int,
    options: ArrangeOptions,
    capo: int,
    cfg: LevelConfig | None = None,
) -> TabIR:
    """Arrange with a fixed capo (frets in the tab are relative to it).

    ``cfg`` replaces the level's preset (e.g. the reports' unfolded melody page).
    """
    cfg = cfg or level_config(level)
    p = _prepare(ls, profile, options, capo, cfg)
    path, total = _solve(p.events, p.cands, profile, p.cfgs)
    return _path_tab(ls, profile, level, capo, p, path, total)


def alternatives(
    ls: LeadSheet,
    profile: HandProfile,
    level: int,
    options: ArrangeOptions | None = None,
    section: str | None = None,
    k: int | None = None,
    cfg: LevelConfig | None = None,
) -> Iterator[TabIR]:
    """The default tab, then up to ``k`` (``options.k_best``) other versions, cheapest first.

    ``section`` (e.g. ``"P3"``): only that section changes; every other event keeps the default
    tab's notes. ``None``: the whole song may change. All versions use the default tab's capo and
    only rule-checked candidates. ``summary.total_cost`` is always the whole song's cost.

    Lazy: a tab is built when it is asked for (building one takes about a tenth of the search).
    """
    options = options or ArrangeOptions()
    k = k or options.k_best
    cfg = cfg or level_config(level)
    if section is not None and section not in {s.id for s in ls.sections}:
        raise ValueError(f"unknown section {section!r}; known: {[s.id for s in ls.sections]}")
    searched = arrange(ls, profile, level, options, cfg) if options.capo == "auto" else None
    capo = searched.capo if searched is not None else int(options.capo)
    p = _prepare(ls, profile, options, capo, cfg)
    best, best_total = _solve(p.events, p.cands, profile, p.cfgs)
    yield searched or _path_tab(ls, profile, level, capo, p, best, best_total)

    free = [section is None or e.section == section for e in p.events]
    cands = [c if f else [c[b]] for c, f, b in zip(p.cands, free, best, strict=True)]
    paths = _solve_kbest(p.events, cands, profile, p.cfgs, k + 1)
    others = [
        ([i if f else b for i, f, b in zip(path, free, best, strict=True)], total)
        for path, total in paths
    ]
    for path, total in [o for o in others if o[0] != best][:k]:
        tab = _path_tab(ls, profile, level, capo, p, path, total)
        if searched is not None:
            tab.summary.capo_costs = searched.summary.capo_costs
            tab.summary.capo_auto = True
        yield tab


@dataclass(frozen=True)
class _Problem:
    events: list[Event]
    cands: list[list[Candidate]]
    cfgs: list[LevelConfig]  # per event: a section can have its own level
    register_cost: float
    warnings: list[str]


def _path_tab(
    ls: LeadSheet,
    profile: HandProfile,
    level: int,
    capo: int,
    p: _Problem,
    path: Sequence[int],
    total: float,
) -> TabIR:
    chosen = [p.cands[t][k] for t, k in enumerate(path)]
    total += p.register_cost
    return _build_tab(ls, profile, level, capo, p.events, chosen, total, p.cfgs, list(p.warnings))


def _prepare(
    ls: LeadSheet, profile: HandProfile, options: ArrangeOptions, capo: int, cfg: LevelConfig
) -> _Problem:
    """The song's problem, with ``options.overrides`` applied to their sections."""
    base = _prepare_uniform(ls, profile, options, capo, cfg)
    settings = {
        s: (o.level, o.texture) for s, o in options.overrides.items() if o.level or o.texture
    }
    if not settings:
        return base
    if unknown := settings.keys() - {s.id for s in ls.sections}:
        raise ValueError(f"unknown sections {sorted(unknown)}")
    path, _ = _solve(base.events, base.cands, profile, base.cfgs)
    # (event, candidates, level config) of every event, from the setting its slot's section has.
    # By slot, because a texture event can carry the id of the section before it.
    merged = [
        (e, [cs[k]], cfg)
        for e, cs, k in zip(base.events, base.cands, path, strict=True)
        if section_at(ls, e.slot) not in settings
    ]
    register_cost, warnings = _share(merged, base) * base.register_cost, list(base.warnings)
    for level, texture in sorted(set(settings.values()), key=str):
        c = level_config(level) if level else cfg
        o = options.model_copy(update={"texture": texture}) if texture else options
        p = _prepare_uniform(ls, profile, o, capo, c)
        part = [
            (e, cs, c)
            for e, cs in zip(p.events, p.cands, strict=True)
            if settings.get(section_at(ls, e.slot) or "") == (level, texture)
        ]
        merged += part
        register_cost += _share(part, p) * p.register_cost
        if p.warnings and p.warnings != base.warnings:
            warnings.append("some melody phrases moved by whole octaves")
    merged.sort(key=lambda m: m[0].slot)
    return _Problem(
        retime([e for e, _, _ in merged], ls),
        [cs for _, cs, _ in merged],
        [c for _, _, c in merged],
        register_cost,
        list(dict.fromkeys(warnings)),
    )


def _share(part: Sequence[tuple[Event, list[Candidate], LevelConfig]], whole: _Problem) -> float:
    """The part of the whole song's melody events that is in ``part``."""
    n = sum(e.melody_midi is not None for e in whole.events)
    return sum(e.melody_midi is not None for e, _, _ in part) / n if n else 0.0


def _prepare_uniform(
    ls: LeadSheet, profile: HandProfile, options: ArrangeOptions, capo: int, cfg: LevelConfig
) -> _Problem:
    """Events (texture and phrase octaves applied) and their rule-valid candidates."""
    warnings: list[str] = []
    texture = resolve_texture(options, cfg)
    spec = texture_spec(texture)

    indian = options.indian_mode != "off" and is_indian(ls)
    events = build_events(ls, cfg.min_note_s, cfg.ornaments, indian)
    if options.sections is not None:
        keep = set(options.sections)
        events = [e for e in events if e.section in keep]
    events, register_cost, notes = _set_registers(events, ls, profile.tuning, capo, cfg)
    warnings += notes
    events = expand_events(events, ls, spec, cfg, indian)
    allowed = None
    if indian and ls.key is not None and ls.key.allowed_pcs:
        allowed = frozenset(ls.key.allowed_pcs)

    cache: dict[tuple[object, ...], list[Candidate]] = {}
    vmemo: dict[tuple[object, ...], list[Voicing]] = {}
    cands: list[list[Candidate]] = []
    for ev in events:
        key = (
            ev.melody_midi,
            ev.bass_target_pc,
            ev.bass_midi,
            ev.chord_pcs,
            ev.root_pc,
            ev.beat_pos,
            ev.kind,
            ev.top_midi,
            ev.alt_fifth,
            ev.drone,
            ev.sam,
        )
        if key not in cache:
            table = _voicing_table(ev, profile, cfg, capo, vmemo) if spec.voicing_notes else None
            cache[key] = candidates(ev, profile, cfg, capo, texture, table, allowed)
        cands.append(cache[key])
    return _Problem(events, cands, [cfg] * len(events), register_cost, warnings)


class _Steps:
    """Per-event arrays for the transition cost, shared by both solvers."""

    def __init__(
        self,
        events: Sequence[Event],
        cands: Sequence[Sequence[Candidate]],
        profile: HandProfile,
        cfgs: Sequence[LevelConfig],
    ) -> None:
        self.profile, self.cfgs = profile, cfgs
        self.local = [np.array([c.local for c in cs]) for cs in cands]
        self.lohi = [_low_high(c) for c in cands]
        self.string = [_melody_string_array(c) for c in cands]  # 0 = no melody
        self.fretted = [
            np.array([c.melody is not None and c.melody[1] > 0 for c in cs]) for cs in cands
        ]
        self.slide_into = [
            t > 0 and _slides(events[t - 1]) and events[t].melody_midi is not None
            for t in range(len(events))
        ]
        self.times = [e.t_s for e in events]

    def cost(
        self, t: int, base: IntArray, last_t: FloatArray, string: IntArray, fretted: npt.NDArray
    ) -> tuple[FloatArray, IntArray]:
        """(cost, new frame base) from previous states (rows) to the candidates of step ``t``."""
        move, new_base = frame_move(base, last_t, *self.lohi[t], self.times[t], self.profile)
        same = (string[:, None] == self.string[t][None, :]) & (self.string[t][None, :] > 0)
        out = self.cfgs[t].w.move * move - LEGATO_BONUS * same
        if self.slide_into[t]:
            out = out + SLIDE_BREAK * ~(same & (fretted[:, None] & self.fretted[t][None, :]))
        return np.asarray(out, dtype=np.float64), new_base


def _solve(
    events: Sequence[Event],
    cands: Sequence[Sequence[Candidate]],
    profile: HandProfile,
    cfgs: Sequence[LevelConfig],
) -> tuple[list[int], float]:
    if not events:
        return [], 0.0
    st = _Steps(events, cands, profile, cfgs)
    # carried (frame base, time of the last fretted event) along each candidate's best path
    low = [lo for lo, _ in st.lohi]
    base: list[IntArray] = [low[0]]
    last_t: list[FloatArray] = [np.where(low[0] >= 0, st.times[0], 0.0)]
    new_bases: list[IntArray] = [low[0][None, :]]  # [t] = new base per (prev, cur) pair

    def trans(t: int, back: IntArray | None) -> FloatArray:
        if back is not None:  # step t-1's back-pointers exist: fix its carried state
            base.append(new_bases[t - 1][back, np.arange(len(back))])
            last_t.append(np.where(low[t - 1] >= 0, st.times[t - 1], last_t[t - 2][back]))
        cost, nb = st.cost(t, base[t - 1], last_t[t - 1], st.string[t - 1], st.fretted[t - 1])
        new_bases.append(nb)
        return cost

    return viterbi(st.local, trans)


def _solve_kbest(
    events: Sequence[Event],
    cands: Sequence[Sequence[Candidate]],
    profile: HandProfile,
    cfgs: Sequence[LevelConfig],
    k: int,
) -> list[tuple[list[int], float]]:
    """The k cheapest paths; every kept history carries its own hand frame and time."""
    if not events:
        return []
    st = _Steps(events, cands, profile, cfgs)
    n_ev = len(events)
    # state of each entry of the previous step: frame base, event index of the last fretted event
    base = st.lohi[0][0]
    last = np.where(base >= 0, 0, _NONE)
    group = np.zeros(0, dtype=np.int64)
    new_base = np.zeros((0, 0), dtype=np.int64)
    times = np.array([*st.times, 0.0])  # index -1 = nothing fretted yet

    def trans(t: int, cand: IntArray, parent: IntArray | None) -> tuple[FloatArray, IntArray]:
        nonlocal base, last, group, new_base
        if parent is not None:
            base = new_base[group[parent], cand]
            last = np.where(st.lohi[t - 1][0][cand] >= 0, t - 1, last[parent])
        string, fretted = st.string[t - 1][cand], st.fretted[t - 1][cand]
        key = (((base + 1) * (n_ev + 1) + last + 1) * 7 + string) * 2 + fretted
        _, first, inverse = np.unique(key, return_index=True, return_inverse=True)
        group = np.asarray(inverse, dtype=np.int64)
        cost, new_base = st.cost(t, base[first], times[last[first]], string[first], fretted[first])
        return cost, group

    return kbest_viterbi(st.local, trans, k)


def _slides(ev: Event) -> bool:
    return ev.ornament is not None and ev.ornament[0] == "slide"


def _shape_id(c: Candidate) -> str:
    parts = []
    if c.melody is not None:
        parts.append("melody" + {12: "_8va", -12: "_8vb"}.get(c.octave_shift, ""))
    if c.voicing is not None:
        parts.append(f"voicing:{c.voicing}")
    else:
        if c.bass is not None:
            parts.append("open_bass" if c.bass[1] == 0 else "bass")
        if c.harmony:
            parts.append("fill")
    return "+".join(parts)


def _role(note: tuple[int, int], c: Candidate, drone: bool = False) -> str:
    if note == c.melody:
        return "melody"
    if note == c.bass:
        return "drone" if drone else "bass"
    return "harmony"


def _technique(ev: Event, c: Candidate, nxt: Candidate | None, cfg: LevelConfig) -> str | None:
    """The melody note's technique from the event's ornament, if it can be played here."""
    if ev.ornament is None or c.melody is None:
        return None
    kind, value = ev.ornament
    s, f = c.melody
    if kind == "slide":
        target = nxt.melody if nxt is not None else None
        ok = target is not None and target[0] == s and target[1] > 0
        return "slide_to" if ok and f > 0 else None
    if kind == "vibrato":
        return "vibrato" if f > 0 else None
    if kind == "bend":
        return f"bend:{value}" if f > 0 and value > 0 else None
    g = f + value  # grace: same string
    return f"grace:{g}" if 0 <= g <= cfg.max_fret and g != f else None


def _build_tab(
    ls: LeadSheet,
    profile: HandProfile,
    level: int,
    capo: int,
    events: Sequence[Event],
    chosen: Sequence[Candidate],
    total: float,
    cfgs: Sequence[LevelConfig],
    warnings: list[str],
) -> TabIR:
    tuning = tuple(profile.tuning)
    n_bars = max(
        [ls.grid.n_slots // bar_slots(ls) + (ls.grid.n_slots % bar_slots(ls) > 0)]
        + [(e.slot + e.dur_slots - 1) // bar_slots(ls) + 1 for e in events]
    )
    tempos = bar_tempos(ls, n_bars)
    beat_bpm = beat_tempos(ls, n_bars)
    bars = [
        Bar(
            index=i,
            section=section_at(ls, i * bar_slots(ls)),
            tempo_bpm=tempos[i],
            beat_tempos=beat_bpm[i],
        )
        for i in range(n_bars)
    ]

    frame: int = _NONE
    last_t = 0.0
    fast = 0
    played_melody = shifted = dropped = 0
    chord_cov: list[float] = []
    next_melody: list[Candidate | None] = [None] * len(events)
    upcoming: Candidate | None = None
    for i in range(len(events) - 1, -1, -1):
        next_melody[i] = upcoming
        if events[i].melody_midi is not None:
            upcoming = chosen[i]
    for i, (ev, c) in enumerate(zip(events, chosen, strict=True)):
        w = cfgs[i].w
        if ev.melody_midi is not None:
            if c.melody is None:
                dropped += 1
            else:
                played_melody += 1
                shifted += c.octave_shift != 0
        if c.is_rest:
            continue
        move = 0.0
        if c.position is not None:
            lo, hi = _low_high([c])
            m, nb = frame_move([frame], [last_t], lo, hi, ev.t_s, profile)
            move = float(m[0, 0])
            new_frame = int(nb[0, 0])
            if frame != _NONE and new_frame != frame:
                fast += _too_fast(frame, new_frame, max(ev.t_s - last_t, 1e-3), profile)
            frame, last_t = new_frame, ev.t_s
        if ev.chord_pcs:
            pcs = {tuning[s - 1] + capo + f for s, f in c.notes}
            chord_cov.append(len(set(ev.chord_pcs) & {p % 12 for p in pcs}) / len(ev.chord_pcs))
        tech = _technique(ev, c, next_melody[i], cfgs[i])
        notes = [
            TabNote(
                string=s,
                fret=f,
                midi=tuning[s - 1] + capo + f,
                role=_role((s, f), c, ev.drone),
                technique=tech if (s, f) == c.melody else None,
            )
            for s, f in c.notes
        ]
        bars[ev.bar].events.append(
            TabEvent(
                slot=ev.slot,
                dur_slots=ev.dur_slots,
                notes=notes,
                shape=Shape(
                    id=_shape_id(c),
                    barre=None if c.barre_abs is None else c.barre_abs - capo,
                    fingers=c.fingers,
                    span_mm=round(c.span_mm, 2),
                    position_fret=0 if c.position is None else c.position - capo,
                ),
                cost=EventCost(
                    phys=round(w.phys * c.c_phys, 4),
                    music=round(c.c_music, 4),
                    move=round(w.move * move, 4),
                ),
            )
        )
    n_mel = sum(e.melody_midi is not None for e in events)
    if shifted:
        warnings.append(f"{shifted} melody notes moved by a further octave to fit the level")
    if dropped:
        warnings.append(f"{dropped} melody notes left out (no playable position)")
    spans = [c.span_mm for c in chosen]
    tab = TabIR(
        leadsheet_sha=ls.audio.sha256,
        profile=profile,
        level=level,
        capo=capo,
        tuning=list(tuning),
        tempo_bpm=ls.tempo_bpm,
        start_s=round(ls.beats[0].t, 4),
        time_sig=(ls.meter.beats_per_bar, 4),
        subdiv=ls.grid.subdiv,
        bars=bars,
        summary=TabSummary(
            total_cost=round(total, 4),
            max_span_mm=round(max(spans, default=0.0), 2),
            fast_moves=fast,
            melody_coverage=round(played_melody / n_mel, 4) if n_mel else 0.0,
            chord_coverage=round(sum(chord_cov) / len(chord_cov), 4) if chord_cov else 0.0,
            difficulty=0.0,
        ),
        warnings=warnings,
    )
    tab.summary.difficulty = round(tab_difficulty(tab), 4)
    return tab


def _too_fast(prev: int, cur: int, dt: float, profile: HandProfile) -> bool:
    """True if the Fitts move time from abs fret ``prev`` to ``cur`` exceeds ``dt`` seconds."""
    L = profile.scale_length_mm
    D = abs(fret_pos_mm(cur, L) - fret_pos_mm(prev, L))
    return move_time(D, fret_width_mm(cur, L), profile.fitts.a, profile.fitts.b) > dt
