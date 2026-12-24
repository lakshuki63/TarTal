"""Files of the backend, all under ``Settings.api_dir``.

``uploads/{job_id}``                    the uploaded file, deleted after Listen
``cache/{sha}/``                        Listen's step cache; ``stems/`` is deleted after Listen
``leadsheets/{sha}/{variant}.json``     finished lead sheets, kept as the upload cache

``variant`` hashes the model versions and the Listen options, because Listen's own cache keeps only
the last variant of a song and two users may ask for different ones.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from tartal.listen.cache import atomic_path
from tartal.schema import LeadSheet


def variant_key(versions: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(versions, sort_keys=True).encode()).hexdigest()[:16]


class Storage:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.uploads = root / "uploads"
        self.cache_root = root / "cache"

    def upload_path(self, job_id: str) -> Path:
        self.uploads.mkdir(parents=True, exist_ok=True)
        return self.uploads / job_id

    def leadsheet_path(self, sha: str, variant: str) -> Path:
        return self.root / "leadsheets" / sha / f"{variant}.json"

    def has_leadsheet(self, sha: str, variant: str) -> bool:
        return self.leadsheet_path(sha, variant).is_file()

    def save_leadsheet(self, ls: LeadSheet, variant: str) -> None:
        with atomic_path(self.leadsheet_path(ls.audio.sha256, variant)) as tmp:
            tmp.write_text(ls.model_dump_json(), encoding="utf-8")

    def load_leadsheet(self, sha: str, variant: str) -> LeadSheet:
        text = self.leadsheet_path(sha, variant).read_text(encoding="utf-8")
        return LeadSheet.model_validate_json(text)

    def delete_upload(self, job_id: str) -> None:
        (self.uploads / job_id).unlink(missing_ok=True)

    def delete_stems(self, sha: str) -> None:
        """The separated audio of a song. Listen's analysis files (no audio) stay."""
        stems = self.cache_root / sha / "stems"
        if stems.exists():
            shutil.rmtree(stems)

    def leftover_uploads(self) -> list[str]:
        return [p.name for p in self.uploads.iterdir()] if self.uploads.is_dir() else []

    def leftover_stems(self) -> list[str]:
        """sha of every song that still has stems."""
        return sorted(p.parent.name for p in self.cache_root.glob("*/stems"))
