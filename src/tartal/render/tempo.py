"""Tempo map for playback: where the rendered score changes tempo so it plays at the song's times.

The tab carries each beat's real tempo (``Bar.beat_tempos``, from the lead sheet's beat grid). Each
bar starts with the tempo that lands on its real end; inside a bar, a beat gets its own tempo only
when it would otherwise end more than ``MAX_ERR_S`` from the song's beat (or its tempo jumps by more
than ``MAX_RATIO``). Every correction absorbs the error so far, so it never accumulates. Few
markings, every beat within ~``MAX_ERR_S`` (+ the rounding of an integer mid-bar tempo).

alphaTab 1.9.0 (checked with ``scripts/check_alphatex.mjs``): a bar-start ``\\tempo 86.53`` may
have decimals, a mid-bar beat effect ``{tempo 86}`` must be an integer; the rounding error is
absorbed by the next correction. ``MAX_ERR_S`` = one beat-tracker frame (Beat This!: 20 ms), so
tracker jitter does not litter the score with tempo marks.

One beat = one quarter (time signature ``(bpb, 4)``); a beat is ``subdiv`` slots. Used by the
alphaTex renderer (``{tempo X}`` / ``\\tempo X``) and by ``eval.timing`` (what alphaTab plays).
"""

from __future__ import annotations

from tartal.schema import TabIR

MAX_ERR_S = 0.020
MAX_RATIO = 0.08
BAR_RATIO = 0.002  # bar-start tempos: 0.2 % (~1 ms per 0.5 s beat)
MIN_BEAT_S = 0.05  # never ask for a beat shorter than this when correcting


def beat_slots(tab: TabIR) -> int:
    return tab.subdiv * 4 // tab.time_sig[1]


def real_beat_tempos(tab: TabIR) -> list[float]:
    """The song's tempo for every beat of the tab, in order."""
    bpb = tab.time_sig[0]
    out: list[float] = []
    for bar in tab.bars:
        if bar.beat_tempos is not None and len(bar.beat_tempos) == bpb:
            out += bar.beat_tempos
        else:
            out += [bar.tempo_bpm or tab.tempo_bpm] * bpb
    return out or [tab.tempo_bpm]


def tempo_map(
    tab: TabIR, max_err_s: float = MAX_ERR_S, max_ratio: float = MAX_RATIO
) -> list[tuple[int, float]]:
    """(slot, bpm) tempo changes, the first at slot 0. Bar starts: 0.01 bpm; mid-bar: whole bpm.

    Each bar starts with the tempo that lands on the bar's real end (written only when it differs
    from the current one by > ``BAR_RATIO``). A beat gets its own tempo (integer inside a bar) only
    when, without it, the beat would end > ``max_err_s`` from the song's next beat, or its tempo
    jumps by > ``max_ratio``; that tempo lands on the song's next beat.
    """
    step = beat_slots(tab)
    bpb = tab.time_sig[0]
    durs = [60.0 / bpm for bpm in real_beat_tempos(tab)]
    changes: list[tuple[int, float]] = []
    cur = 0.0
    played = real = 0.0
    for k, real_dur in enumerate(durs):
        bar_start = k % bpb == 0
        new = cur
        if bar_start:
            bar = durs[k : k + bpb]
            need = max(real + sum(bar) - played, MIN_BEAT_S * len(bar))  # land on the bar's end
            target = round(len(bar) * 60.0 / need, 2)
            if not changes or abs(target / cur - 1.0) > BAR_RATIO:
                new = target
        # predictive: would this beat end more than max_err_s away from the song's next beat?
        miss = played + 60.0 / new - (real + real_dur)
        if abs(miss) > max_err_s or abs(60.0 / real_dur / new - 1.0) > max_ratio:
            need = max(real + real_dur - played, MIN_BEAT_S)  # land on the song's next beat
            new = round(60.0 / need, 2 if bar_start else 0)
        if new != cur:
            cur = new
            changes.append((k * step, cur))
        played += 60.0 / cur
        real += real_dur
    return changes


def playback_beat_starts(tab: TabIR, changes: list[tuple[int, float]] | None = None) -> list[float]:
    """Playback time (s, from slot 0) of every beat start, plus the end of the last beat."""
    changes = changes if changes is not None else tempo_map(tab)
    step = beat_slots(tab)
    at = dict(changes)
    n_beats = len(real_beat_tempos(tab))
    t, cur = 0.0, changes[0][1]
    out = [0.0]
    for k in range(n_beats):
        cur = at.get(k * step, cur)
        t += 60.0 / cur
        out.append(t)
    return out
