"""Download pretrained weights into ~/.cache/tartal and verify checksums.

    uv run --extra models python scripts/fetch_weights.py [--only rmvpe]

RMVPE is fetched here with a pinned SHA-256. Demucs and Beat This! use their own caches
(torch.hub); this script just warms them. Basic Pitch and the chord recogniser ship their
weights inside their packages. Weights are never committed (see .gitignore).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tartal.paths import weights_dir


@dataclass(frozen=True)
class Weight:
    name: str
    url: str
    sha256: str | None  # None = not pinned yet: prints the hash so you can pin it
    filename: str
    licence: str


WEIGHTS = {
    "rmvpe": Weight(
        name="rmvpe",
        # RMVPE checkpoint as distributed by the RVC project (MIT); code is Apache-2.0 (vendored).
        url="https://huggingface.co/lj1995/VoiceConversionWebUI/resolve/main/rmvpe.pt",
        sha256="6d62215f4306e3ca278246188607209f09af3dc77ed4232efdd069798c4ec193",
        filename="rmvpe.pt",
        licence="MIT (RVC project distribution); model code Apache-2.0",
    ),
}


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(w: Weight, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / w.filename
    if not dest.exists():
        print(f"[{w.name}] downloading {w.url}")
        tmp = dest.with_suffix(dest.suffix + ".part")
        urllib.request.urlretrieve(w.url, tmp)
        tmp.replace(dest)
    digest = sha256_of(dest)
    if w.sha256 in (None, "PIN_ME"):
        print(f"[{w.name}] not pinned; sha256={digest}  <- pin this in scripts/fetch_weights.py")
    elif digest != w.sha256:
        dest.unlink()
        raise SystemExit(f"[{w.name}] checksum mismatch: got {digest}, want {w.sha256}")
    else:
        print(f"[{w.name}] ok {dest} ({dest.stat().st_size / 1e6:.1f} MB)")
    return dest


def warm_torch_hub() -> None:
    from demucs.pretrained import get_model

    get_model("htdemucs_6s")
    print("[demucs] htdemucs_6s cached")
    from beat_this.inference import load_checkpoint

    load_checkpoint("final0")
    print("[beat_this] final0 cached")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(WEIGHTS), default=None)
    ap.add_argument("--skip-hub", action="store_true", help="do not warm Demucs/Beat This! caches")
    args = ap.parse_args()
    for name, w in WEIGHTS.items():
        if args.only in (None, name):
            fetch(w, weights_dir())
    if args.only is None and not args.skip_hub:
        warm_torch_hub()


if __name__ == "__main__":
    main()
