"""``listen(path) -> LeadSheet``: audio -> stems -> beats, melody, chords, bass -> lead sheet.

Every step is cached by audio sha256 + step version (``cache.py``); GPU memory is freed
between models (``gpu.py``); ``on_progress(stage, fraction)`` feeds the future backend.
Western-generic: Indian enrichments (Sa, drone, ornaments, tala) arrive on day 6.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache as memo
from pathlib import Path
from typing import Any, ClassVar, Protocol

import numpy as np
import soxr

from tartal import __version__
from tartal.schema import AudioInfo as AudioInfoModel
from tartal.schema import Grid, LeadSheet, Melody, Meter, Provenance

from . import bass, beats, chords, instrumental, melody, notes, sections, separate, tonic
from .audio import MAX_BYTES, AudioTooLarge, Mode, load_audio, sha256_file
from .cache import Cache, atomic_path
from .gpu import StepTiming, gpu_step
from .grid import n_slots, slot_to_time

log = logging.getLogger(__name__)

PIPELINE_VERSION = "listen-5"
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

    def separate(self, stereo: np.ndarray, sr: int, device: str) -> dict[str, np.ndarray]:
        return separate.separate(stereo, sr, device)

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


def model_versions(backend: Backend, beats_per_bar: int | None = None) -> dict[str, str]:
    """Cache key of the lead sheet: model and step versions plus the user's meter override."""
    return backend.versions | {
        "notes": notes.VERSION,
        "instrumental": instrumental.VERSION,
        "meter": str(beats_per_bar or "auto"),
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
) -> ListenResult:
    """Audio file -> lead sheet, written to ``{cache}/{sha}/leadsheet@1.0.json``.

    ``force``: step names from ``STEPS`` to recompute, or ``"all"``.
    ``beats_per_bar``: the user's meter (2-12) when the detected one is wrong.
    """
    if beats_per_bar is not None and not 2 <= beats_per_bar <= 12:
        raise ValueError(f"beats_per_bar must be 2-12, got {beats_per_bar}")
    path = Path(path)
    be: Backend = backend if backend is not None else ModelBackend()
    progress = on_progress or (lambda stage, fraction: None)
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
    versions = model_versions(be, beats_per_bar)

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
) -> LeadSheet:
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
    beat_list, bpb = beats.build_beats(beat_t, down_t, beats_per_bar)
    if len(beat_list) < 2:
        warnings.append("fewer than 2 beats found: using a 120 bpm grid from 0 s")
        beat_list, bpb = beats.build_beats(np.arange(0.0, duration + 0.5, 0.5), np.array([0.0]))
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
    f0 = melody.f0_hz(track)
    rmvpe_notes = notes.segment_notes(f0, track["conf"], melody.HOP_S)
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
    return LeadSheet(
        audio=AudioInfoModel(
            sha256=sha,
            duration_s=round(float(meta["duration_s"]), 3),
            sr=44100,
            trimmed_to_s=meta["trimmed_to_s"],
        ),
        provenance=Provenance(created_at=datetime.now(UTC), models=versions),
        meter=Meter(beats_per_bar=bpb),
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
        warnings=warnings,
    )
