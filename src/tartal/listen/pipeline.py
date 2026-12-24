"""``listen(path) -> LeadSheet``: audio -> stems -> beats, melody, chords, bass -> lead sheet.

Every step is cached by audio sha256 + step version (``cache.py``); GPU memory is freed
between models (``gpu.py``); ``on_progress(stage, fraction)`` feeds the future backend.
Indian mode (stage 6, ``indian_mode``: auto | on | off): Sa from the f0 histogram (+ drone/bass
evidence), raga pitch set, drone regions, gamak segmentation of the vocal f0 (slide / vibrato /
bend / grace) and, when the user names it, tala bars from sam. ``auto`` turns it on when drone
regions cover > 30 % of the song and a held tone sounds through them (``configs/indian.yaml``).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache as memo
from pathlib import Path
from typing import Any, ClassVar, Literal, Protocol

import numpy as np
import soxr

from tartal import __version__
from tartal.schema import AudioInfo as AudioInfoModel
from tartal.schema import Grid, Key, LeadSheet, Melody, Meter, Provenance
from tartal.schema import Tonic as TonicModel

from . import bass, beats, chords, instrumental, melody, notes, sections, separate, tonic
from .audio import MAX_BYTES, AudioTooLarge, Mode, load_audio, sha256_file
from .cache import Cache, atomic_path
from .gpu import StepTiming, gpu_step
from .grid import n_slots, slot_to_time

log = logging.getLogger(__name__)

PIPELINE_VERSION = "listen-7"
IndianMode = Literal["auto", "on", "off"]
SUBDIV = 4
FALLBACK_VOICED_RATIO = 0.2
STEPS = ("audio", "separate", "beats", "melody", "chroma", "chords", "bass", "fallback_notes")
ProgressFn = Callable[[str, float], None]


class Backend(Protocol):
    """The model calls. Tests swap in fakes; the default runs the real models."""

    @property
    def versions(self) -> dict[str, str]: ...

    def separate(self, stereo: np.ndarray, sr: int, device: str) -> dict[str, np.ndarray]: ...
    def beats(self, mono_22k: np.ndarray, device: str) -> dict[str, np.ndarray]: ...
    def pitch(self, mono_16k: np.ndarray, device: str) -> dict[str, np.ndarray]: ...
    def chroma(self, mono_22k: np.ndarray) -> dict[str, np.ndarray]: ...
    def chords(self, mono_22k: np.ndarray, device: str) -> list[list[Any]]: ...
    def transcribe(self, wav_path: Path) -> dict[str, np.ndarray]: ...


class ModelBackend:
    versions: ClassVar[dict[str, str]] = {
        "demucs": separate.VERSION,
        "beats": beats.VERSION,
        "pitch": melody.VERSION,
        "chroma": chords.CHROMA_VERSION,
        "chords": chords.VERSION,
        "bass": bass.VERSION,
    }

    def __init__(self, on_segment: Callable[[float], None] | None = None) -> None:
        self.on_segment = on_segment

    def separate(self, stereo: np.ndarray, sr: int, device: str) -> dict[str, np.ndarray]:
        return separate.separate(stereo, sr, device, self.on_segment)

    def beats(self, mono_22k: np.ndarray, device: str) -> dict[str, np.ndarray]:
        return beats.detect_beats(mono_22k, device)

    def pitch(self, mono_16k: np.ndarray, device: str) -> dict[str, np.ndarray]:
        return melody.pitch_track(mono_16k, device)

    def chroma(self, mono_22k: np.ndarray) -> dict[str, np.ndarray]:
        return chords.chroma_track(mono_22k)

    def chords(self, mono_22k: np.ndarray, device: str) -> list[list[Any]]:
        return chords.recognise(mono_22k, device)

    def transcribe(self, wav_path: Path) -> dict[str, np.ndarray]:
        return bass.transcribe(wav_path)


@dataclass
class ListenResult:
    leadsheet: LeadSheet
    path: Path
    timings: list[StepTiming] = field(default_factory=list)
    cached: bool = False


def _resample(y: np.ndarray, sr: int, target: int) -> np.ndarray:
    return np.asarray(y if sr == target else soxr.resample(y, sr, target), dtype=np.float32)


def model_versions(
    backend: Backend,
    beats_per_bar: int | None = None,
    indian_mode: IndianMode = "auto",
    tala: str | None = None,
    sam_beat: int = 0,
) -> dict[str, str]:
    """Cache key of the lead sheet: model and step versions plus the user's meter/tala choices."""
    from tartal import indian

    return backend.versions | {
        "notes": notes.VERSION,
        "instrumental": instrumental.VERSION,
        "meter": str(beats_per_bar or "auto"),
        "indian": f"{indian.VERSION}:{indian_mode}",
        "tala": f"{tala}@{sam_beat}" if tala else "none",
        "tonic": tonic.VERSION,
        "sections": sections.VERSION,
        "listen": PIPELINE_VERSION,
        "tartal": __version__,
    }


def listen(
    path: Path | str,
    *,
    force: Iterable[str] = (),
    on_progress: ProgressFn | None = None,
    device: str = "auto",
    mode: Mode = "research",
    cache_root: Path | None = None,
    backend: Backend | None = None,
    beats_per_bar: int | None = None,
    indian_mode: IndianMode = "auto",
    tala: str | None = None,
    sam_beat: int = 0,
) -> ListenResult:
    """Audio file -> lead sheet, written to ``{cache}/{sha}/leadsheet@1.0.json``.

    ``force``: step names from ``STEPS`` to recompute, or ``"all"``.
    ``beats_per_bar``: the user's meter (2-12) when the detected one is wrong.
    ``indian_mode``: Indian enrichments auto | on | off. ``tala`` + ``sam_beat``: bars follow the
    tala's vibhag from that beat (an index into the beats as detected without a tala).
    """
    if beats_per_bar is not None and not 2 <= beats_per_bar <= 12:
        raise ValueError(f"beats_per_bar must be 2-12, got {beats_per_bar}")
    if indian_mode not in ("auto", "on", "off"):
        raise ValueError(f"indian_mode must be auto, on or off, got {indian_mode!r}")
    if tala is not None:
        from tartal.indian.tala import TALAS

        if tala not in TALAS:
            raise ValueError(f"unknown tala {tala!r}; known: {sorted(TALAS)}")
        if beats_per_bar is not None:
            raise ValueError("give a tala or beats_per_bar, not both")
    if sam_beat < 0:
        raise ValueError(f"sam_beat must be >= 0, got {sam_beat}")
    path = Path(path)
    progress = on_progress or (lambda stage, fraction: None)
    be: Backend = (
        backend
        if backend is not None
        else ModelBackend(lambda done: progress("separate", 0.05 + 0.3 * done))
    )
    forced = set(STEPS) if "all" in set(force) else set(force)
    if unknown := forced - set(STEPS) - {"leadsheet"}:
        raise ValueError(f"unknown step(s) {sorted(unknown)}; choose from {STEPS} or 'all'")
    if not path.is_file():
        raise FileNotFoundError(path)
    if mode == "api" and path.stat().st_size > MAX_BYTES:
        raise AudioTooLarge(f"{path.name} is larger than {MAX_BYTES // 2**20} MB")

    t0 = time.perf_counter()
    timings: list[StepTiming] = []
    sha = sha256_file(path)
    cache = Cache(sha, cache_root)
    ls_path = cache.dir / f"leadsheet@{LeadSheet.model_fields['schema_version'].default}.json"
    versions = model_versions(be, beats_per_bar, indian_mode, tala, sam_beat)

    if not forced and ls_path.exists():
        ls = LeadSheet.model_validate_json(ls_path.read_text(encoding="utf-8"))
        if ls.provenance.models == versions:
            timings.append(StepTiming("leadsheet", time.perf_counter() - t0, cached=True))
            progress("done", 1.0)
            return ListenResult(ls, ls_path, timings, cached=True)

    def step(name: str, version: str, fn: Callable[[], Any], kind: Any = "json") -> Any:
        with gpu_step(name, timings) as t:
            value = cache.get_or_compute(name, version, fn, kind, force=name in forced)
            t.cached = cache.last_hit
        return value

    @memo
    def audio() -> Any:
        return load_audio(path, mode=mode, sha=sha)

    @memo
    def stems() -> dict[str, np.ndarray]:
        with gpu_step("separate", timings) as t:
            out = cache.get_or_compute_stems(
                "separate",
                versions["demucs"],
                separate.STEMS,
                44100,
                lambda: be.separate(audio().samples, audio().sr, device),
                force="separate" in forced,
            )
            t.cached = cache.last_hit
        return out

    def stem_path(name: str) -> Path:
        stems()
        return cache.stem_path("separate", versions["demucs"], name)

    progress("audio", 0.0)

    def audio_meta() -> dict[str, Any]:
        a = audio()
        return {"duration_s": a.duration_s, "trimmed_to_s": a.trimmed_to_s, "warnings": a.warnings}

    meta = step("audio", "1", audio_meta)
    progress("separate", 0.05)
    stems_ready = cache.stem_path("separate", versions["demucs"], "vocals").exists()
    if "separate" in forced or not stems_ready:
        stems()
    progress("beats", 0.35)
    bt = step(
        "beats",
        versions["beats"],
        lambda: be.beats(_resample(audio().samples.mean(1), 44100, beats.SR), device),
        "npz",
    )
    progress("melody", 0.45)

    def pitch() -> dict[str, np.ndarray]:
        src = separate.melody_source(stems())
        y16 = _resample(stems()[src], 44100, melody.SR)
        fallback = separate.instrument_source(stems())
        return be.pitch(y16, device) | {"source": np.array(src), "fallback": np.array(fallback)}

    track = step("melody", versions["pitch"], pitch, "npz")
    progress("chroma", 0.6)
    chroma = step(
        "chroma",
        versions["chroma"],
        lambda: be.chroma(
            _resample(separate.harmonic_sum(stems(), include_drums=False), 44100, chords.SR)
        ),
        "npz",
    )
    progress("chords", 0.68)
    raw_chords = step(
        "chords",
        versions["chords"],
        lambda: be.chords(_resample(separate.harmonic_sum(stems()), 44100, chords.SR), device),
    )
    progress("bass", 0.8)
    bass_events = step("bass", versions["bass"], lambda: be.transcribe(stem_path("bass")), "npz")
    progress("assemble", 0.9)

    fallback_stem = str(track["fallback"])

    def fallback_events() -> np.ndarray:
        ev = step(
            "fallback_notes",
            f"{versions['bass']}-{fallback_stem}",
            lambda: be.transcribe(stem_path(fallback_stem)),
            "npz",
        )
        return np.asarray(ev["notes"])

    ls = _assemble(
        sha,
        meta,
        bt,
        track,
        chroma,
        raw_chords,
        bass_events,
        fallback_events,
        versions,
        beats_per_bar,
        indian_mode,
        tala,
        sam_beat,
    )
    with atomic_path(ls_path) as tmp:
        tmp.write_text(ls.model_dump_json(indent=1), encoding="utf-8")
    timings.append(StepTiming("total", time.perf_counter() - t0))
    progress("done", 1.0)
    return ListenResult(ls, ls_path, timings, cached=False)


def _assemble(
    sha: str,
    meta: dict[str, Any],
    bt: dict[str, np.ndarray],
    track: dict[str, np.ndarray],
    chroma: dict[str, np.ndarray],
    raw_chords: list[list[Any]],
    bass_events: dict[str, np.ndarray],
    fallback_events: Callable[[], np.ndarray],
    versions: dict[str, str],
    beats_per_bar: int | None = None,
    indian_mode: IndianMode = "off",
    tala: str | None = None,
    sam_beat: int = 0,
) -> LeadSheet:
    from tartal.indian import drone as drone_mod
    from tartal.indian import gamak, raga
    from tartal.indian import tala as tala_mod
    from tartal.indian import tonic as sa_mod
    from tartal.indian.config import indian_config

    warnings = list(meta["warnings"])
    duration = float(meta["trimmed_to_s"] or meta["duration_s"])
    source = str(track["source"])
    fb_stem = str(track["fallback"])
    instrumental_song = source != "vocals"  # RMVPE is a vocal model: Basic Pitch on instruments
    events: np.ndarray | None = None

    def poly_notes() -> np.ndarray:
        nonlocal events
        events = fallback_events() if events is None else events
        return events

    beat_t, down_t = bt["beats"], bt["downbeats"]
    if instrumental_song and beats.irregular(beat_t):
        fixed = beats.regularise_beats(beat_t, down_t, poly_notes()[:, 0], beats_per_bar)
        if fixed is not None:
            beat_t, down_t, bpb_fixed = fixed
            warnings.append(
                f"irregular beats: rebuilt {bpb_fixed} even beats per detected bar from the notes"
            )
    if not instrumental_song:
        beat_t, n_added = beats.fill_missing_beats(beat_t)
        if n_added:
            warnings.append(f"missing beats: {n_added} even beats added in gaps the tracker left")
    beat_list, bpb = beats.build_beats(beat_t, down_t, beats_per_bar)
    if len(beat_list) < 2:
        warnings.append("fewer than 2 beats found: using a 120 bpm grid from 0 s")
        beat_list, bpb = beats.build_beats(np.arange(0.0, duration + 0.5, 0.5), np.array([0.0]))
    if tala is not None:
        if sam_beat >= len(beat_list):
            raise ValueError(f"sam_beat {sam_beat} is past the last of {len(beat_list)} beats")
        beat_list = tala_mod.regroup(beat_list, tala, sam_beat)
        bpb = tala_mod.bar_beats(tala)
        if sam_beat:
            warnings.append(f"tala {tala}: {sam_beat} beat(s) before sam dropped")
    beat_t = np.array([b.t for b in beat_list])
    total_slots = n_slots(duration, beat_t, SUBDIV)
    slots_per_bar = bpb * SUBDIV

    chord_spans = chords.quantise_chords(
        [chords.RawChord(float(a), float(b), str(lab)) for a, b, lab in raw_chords],
        beat_t,
        chroma["chroma"],
        chroma["t"],
        SUBDIV,
    )
    secs = sections.build_sections(chord_spans, total_slots, slots_per_bar)

    floor = None
    if instrumental_song:
        warnings.append(f"vocal stem near-silent: melody from Basic Pitch on the '{fb_stem}' stem")
        floor = instrumental.register_floor(poly_notes())
        if floor is not None:
            warnings.append(f"two registers: notes under MIDI {floor} kept out of the melody")
    # Indian mode: drone regions decide `auto`; a held tone must sound through them
    icfg = indian_config()
    regions = drone_mod.drone_regions(chord_spans, total_slots, slots_per_bar)
    ratio = drone_mod.drone_ratio(regions, total_slots)
    chroma_t = np.asarray(chroma["t"], dtype=np.float64)
    chroma_f = np.asarray(chroma["chroma"], dtype=np.float64).reshape(-1, 12)
    in_region = np.zeros(len(chroma_t), dtype=bool)
    for r in regions:
        a = slot_to_time(r.start_slot, beat_t, SUBDIV)
        b = slot_to_time(r.end_slot, beat_t, SUBDIV)
        in_region |= (chroma_t >= a) & (chroma_t < b)
    tone = drone_mod.has_drone_tone(chroma_f[in_region]) if in_region.any() else False
    indian_on = indian_mode == "on" or (
        indian_mode == "auto" and ratio > icfg.drone.auto_ratio and tone
    )
    sa_est: TonicModel | None = None
    if indian_on:
        drone_frames = chroma_f[in_region] if in_region.any() else chroma_f
        drone_chroma = drone_frames.mean(axis=0) if len(drone_frames) else None
        bn = np.asarray(bass_events["notes"], dtype=np.float64).reshape(-1, 4)
        bass_rows = np.column_stack([bn[:, 2], bn[:, 1] - bn[:, 0]]) if len(bn) else None
        if instrumental_song:
            pn = poly_notes()
            pn = pn[pn[:, 2] >= floor] if floor is not None else pn
            sa_est = sa_mod.sa_from_cents(
                100.0 * pn[:, 2], pn[:, 1] - pn[:, 0], drone_chroma, bass_rows
            )
        else:
            sa_est = sa_mod.estimate_sa(melody.f0_hz(track), track["conf"], drone_chroma, bass_rows)

    f0 = melody.f0_hz(track)
    if indian_on and sa_est is not None and not instrumental_song:
        raw_hz = melody.f0_hz(track, threshold=-1.0)
        t_f0 = np.arange(len(raw_hz)) * melody.HOP_S
        rmvpe_notes = gamak.segment_f0(
            t_f0, sa_mod.hz_to_cents(raw_hz), track["conf"], sa_mod.sa_offset_cents(sa_est)
        )
    else:
        rmvpe_notes = notes.segment_notes(f0, track["conf"], melody.HOP_S)
    if not instrumental_song:
        sung = rmvpe_notes
        rmvpe_notes = instrumental.repair_vocal_octaves(sung)
        n_folded = sum(a.midi != b.midi for a, b in zip(sung, rmvpe_notes, strict=True))
        if n_folded:
            warnings.append(f"{n_folded} unsure sung note(s) moved back an octave to their line")
    by_section: dict[str, str] = {}
    raw = []
    fallback = []
    for s in secs:
        t_a = slot_to_time(s.start_slot, beat_t, SUBDIV)
        t_b = slot_to_time(s.end_slot, beat_t, SUBDIV)
        first, last = s.start_slot == 0, s is secs[-1]
        in_sec = [n for n in rmvpe_notes if (first or n.onset >= t_a) and (last or n.onset < t_b)]
        if instrumental_song or melody.voiced_ratio(f0, t_a, t_b) < FALLBACK_VOICED_RATIO:
            raw += bass.top_line(
                poly_notes(),
                -np.inf if first else t_a,
                np.inf if last else t_b,
                floor=floor,
                fold=instrumental_song,
            )
            by_section[s.id] = f"basic_pitch:{fb_stem}"
            fallback.append(s.id)
        else:
            raw += in_sec
            by_section[s.id] = source
    if fallback and not instrumental_song:
        where = ", ".join(fallback)
        warnings.append(f"melody from Basic Pitch on the '{fb_stem}' stem in {where}")
    raw.sort(key=lambda n: n.onset)
    dropped = sum(n.onset < beat_t[0] - 0.5 * (beat_t[1] - beat_t[0]) / SUBDIV for n in raw)
    if dropped:
        warnings.append(f"{dropped} melody note(s) before the first downbeat dropped")

    chroma_mean = np.asarray(chroma["chroma"]).mean(axis=0) if len(chroma["chroma"]) else None
    tonic_est, key = tonic.estimate_key(chroma_mean if chroma_mean is not None else np.zeros(12))
    drone_out = []
    if indian_on:
        how = "on" if indian_mode == "on" else f"auto: drone {ratio:.0%} of the song"
        if sa_est is None:
            warnings.append(f"indian mode ({how}): no voiced melody, Sa unknown")
        else:
            tonic_est = sa_est
            kept = [n for n in raw if n.onset >= beat_t[0] - 0.5 * (beat_t[1] - beat_t[0]) / SUBDIV]
            key = Key(
                mode="raga",
                allowed_pcs=raga.allowed_pcs(kept, sa_est.pc, icfg.raga.min_share),
                confidence=sa_est.confidence,
            )
            warnings.append(
                f"indian mode ({how}): Sa = {_PC_NAMES[sa_est.pc]} ({sa_est.hz:.1f} Hz)"
            )
        drone_out = regions
    return LeadSheet(
        audio=AudioInfoModel(
            sha256=sha,
            duration_s=round(float(meta["duration_s"]), 3),
            sr=44100,
            trimmed_to_s=meta["trimmed_to_s"],
        ),
        provenance=Provenance(created_at=datetime.now(UTC), models=versions),
        meter=Meter(beats_per_bar=bpb, tala=tala, sam_beat=sam_beat if tala else 0),
        tempo_bpm=round(beats.tempo_bpm(beat_t), 2),
        beats=beat_list,
        grid=Grid(subdiv=SUBDIV, n_slots=total_slots),
        tonic=tonic_est,
        key=key,
        melody=Melody(
            source_by_section=by_section, notes=notes.quantise_notes(raw, beat_t, SUBDIV)
        ),
        chords=chord_spans,
        bass=bass.bass_line(bass_events["notes"], beat_t, SUBDIV),
        sections=secs,
        drone=drone_out,
        warnings=warnings,
    )


_PC_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
