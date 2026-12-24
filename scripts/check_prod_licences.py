"""Licence guard for the production images (standard library only).

    python scripts/check_prod_licences.py                # inside an image: what is installed
    python scripts/check_prod_licences.py --lock uv.lock # what the lock file would install

Fails if a research-only component is present, or if a package is missing from the table "Packages
in the production images" of THIRD_PARTY_NOTICES.md or listed there with a licence we cannot ship.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import tomllib
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = ("madmom", "muscriptor")
DEV_ONLY = ("pytest", "hypothesis", "fakeredis")
SECTION = "## Packages in the production images"
# Non-commercial, unknown, or strong copyleft (LGPL is fine: unmodified, dynamically linked).
UNSHIPPABLE = re.compile(r"\bNC\b|non-?commercial|unknown|(?<!L)GPL", re.I)


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def noticed(text: str) -> dict[str, str]:
    """package -> licence, from the notices table."""
    if SECTION not in text:
        return {}
    section = text.split(SECTION, 1)[1].split("\n## ", 1)[0]
    rows = re.findall(r"^\| ([A-Za-z0-9._-]+) \| ([^|]+) \|", section, re.M)
    return {norm(n): lic.strip() for n, lic in rows if n != "Package" and not n.startswith("-")}


def locked(lock: Path, extra: str) -> set[str]:
    """Runtime packages of tartal plus one extra, on any platform (markers are ignored)."""
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["package"]
    by_name: dict[str, list[dict]] = {}
    for p in packages:
        by_name.setdefault(p["name"], []).append(p)
    root = by_name["tartal"][0]
    todo = root["dependencies"] + root["optional-dependencies"][extra]
    seen: set[tuple[str, str]] = set()
    while todo:
        dep = todo.pop()
        for p in by_name[dep["name"]]:
            if dep.get("version", p["version"]) != p["version"]:
                continue
            todo += [
                d
                for e in dep.get("extra", [])
                for d in p.get("optional-dependencies", {}).get(e, [])
            ]
            if (p["name"], p["version"]) not in seen:
                seen.add((p["name"], p["version"]))
                todo += p.get("dependencies", [])
    return {norm(n) for n, _ in seen}


def problems(packages: set[str], notices: dict[str, str]) -> list[str]:
    out = [f"{p}: research only, must not ship" for p in FORBIDDEN if p in packages]
    for p in sorted(packages - {"tartal", *FORBIDDEN}):
        if p not in notices:
            out.append(f"{p}: missing from THIRD_PARTY_NOTICES.md")
        elif UNSHIPPABLE.search(notices[p]):
            out.append(f"{p}: licence {notices[p]!r} cannot ship")
    return out


def environment_problems(root: Path = ROOT) -> list[str]:
    out = [f"{m}: importable" for m in (*FORBIDDEN, *DEV_ONLY) if importlib.util.find_spec(m)]
    out += [f"{p}: must not be in the image" for p in ("data", "notebooks") if (root / p).exists()]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lock", type=Path, help="check this lock file instead of the environment")
    ap.add_argument("--extra", default="models-cpu")
    args = ap.parse_args()
    notices = noticed((ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8"))
    if args.lock:
        packages, found = locked(args.lock, args.extra), []
    else:
        packages = {norm(d.metadata["Name"]) for d in distributions()}
        found = environment_problems()
    found += problems(packages, notices)
    print("\n".join(found) or f"ok: {len(packages)} packages checked")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
