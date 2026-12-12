"""Per-song step cache keyed by audio sha256 and step version (01-interfaces §8).

Layout: ``{root}/{sha}/{step}@{version}.json|.npz`` and ``{root}/{sha}/stems/{name}@{version}.wav``.
A step reruns only if its own file is missing, its version changed, or it is forced.
Writes are atomic (temp file in the same folder, then ``os.replace``).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

import numpy as np
import soundfile as sf

from tartal.paths import data_dir

Kind = Literal["json", "npz"]
_UNSAFE = re.compile(r"[^A-Za-z0-9._@+=-]+")


def default_root() -> Path:
    return data_dir() / "cache"


def _safe(version: str) -> str:
    return _UNSAFE.sub("_", version)


@contextmanager
def atomic_path(target: Path) -> Iterator[Path]:
    """Yield a temp path next to ``target``; it replaces ``target`` only if the block succeeds."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.stem}.", suffix=target.suffix)
    os.close(fd)
    tmp_path = Path(tmp)
    try:
        yield tmp_path
        os.replace(tmp_path, target)
    finally:
        tmp_path.unlink(missing_ok=True)


class Cache:
    def __init__(self, sha: str, root: Path | None = None) -> None:
        self.sha = sha
        self.dir = (root or default_root()) / sha
        self.last_hit = False

    def path(self, step: str, version: str, kind: Kind) -> Path:
        return self.dir / f"{step}@{_safe(version)}.{kind}"

    def stem_path(self, step: str, version: str, name: str) -> Path:
        return self.dir / "stems" / f"{name}@{_safe(step + '-' + version)}.wav"

    def get_or_compute(
        self,
        step: str,
        version: str,
        fn: Callable[[], Any],
        kind: Kind = "json",
        *,
        force: bool = False,
    ) -> Any:
        path = self.path(step, version, kind)
        if path.exists() and not force:
            self.last_hit = True
            return _read(path, kind)
        value = fn()  # may use the cache itself (e.g. read stems)
        with atomic_path(path) as tmp:
            _write(tmp, kind, value)
        self.last_hit = False
        return value

    def get_or_compute_stems(
        self,
        step: str,
        version: str,
        names: Iterable[str],
        sr: int,
        fn: Callable[[], dict[str, np.ndarray]],
        *,
        force: bool = False,
    ) -> dict[str, np.ndarray]:
        """Mono float32 stems stored as WAV (other tools, e.g. Basic Pitch, read them by path)."""
        paths = {n: self.stem_path(step, version, n) for n in names}
        if not force and all(p.exists() for p in paths.values()):
            self.last_hit = True
            return {n: sf.read(str(p), dtype="float32")[0] for n, p in paths.items()}
        stems = fn()
        for name, p in paths.items():
            with atomic_path(p) as tmp:
                sf.write(str(tmp), stems[name], sr, subtype="FLOAT", format="WAV")
        self.last_hit = False
        return {n: stems[n] for n in paths}


def _read(path: Path, kind: Kind) -> Any:
    if kind == "json":
        return json.loads(path.read_text(encoding="utf-8"))
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def _write(path: Path, kind: Kind, value: Any) -> None:
    if kind == "json":
        path.write_text(json.dumps(value, indent=1), encoding="utf-8")
        return
    with path.open("wb") as f:
        np.savez_compressed(f, **value)
