from __future__ import annotations

import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from .config import settings


SAFE_FILENAME = re.compile(r"[^a-zA-Z0-9._-]+")


def _storage_root_candidates() -> list[Path]:
    backend_root = Path(__file__).resolve().parents[2]
    app_root = backend_root.parent
    candidates = [
        settings.storage_root.resolve(),
        (backend_root / "storage").resolve(),  # legacy local default
        (app_root / "storage").resolve(),      # docker-compose mounted host path
    ]

    unique: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        if path in seen:
            continue
        seen.add(path)
        unique.append(path)
    return unique


def _is_within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def sanitize_filename(filename: str) -> str:
    sanitized = SAFE_FILENAME.sub("_", filename.strip())
    return sanitized or f"upload_{uuid4().hex}.csv"


def project_root(project_id: str) -> Path:
    root = settings.storage_root / "projects" / project_id
    root.mkdir(parents=True, exist_ok=True)
    return root


def ensure_project_layout(project_id: str) -> dict[str, Path]:
    root = project_root(project_id)
    uploads = root / "uploads"
    exports = root / "exports"
    artifacts = root / "artifacts"
    uploads.mkdir(parents=True, exist_ok=True)
    exports.mkdir(parents=True, exist_ok=True)
    artifacts.mkdir(parents=True, exist_ok=True)
    return {"root": root, "uploads": uploads, "exports": exports, "artifacts": artifacts}


def delete_project_layout(project_id: str) -> None:
    for storage_root in _storage_root_candidates():
        projects_root = (storage_root / "projects").resolve()
        target = (projects_root / project_id).resolve()
        if not _is_within(target, projects_root):
            continue
        shutil.rmtree(target, ignore_errors=True)


def save_upload(project_id: str, upload: UploadFile) -> Path:
    layout = ensure_project_layout(project_id)
    safe_name = sanitize_filename(upload.filename or "upload.csv")
    timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S%f")
    destination = layout["uploads"] / f"{timestamp}_{uuid4().hex}_{safe_name}"
    with destination.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)
    return destination


def relative_to_storage(path: Path) -> str:
    return str(path.resolve().relative_to(settings.storage_root))


def absolute_from_storage(relative_path: str) -> Path:
    rel = Path(relative_path)
    for storage_root in _storage_root_candidates():
        candidate = (storage_root / rel).resolve()
        if not _is_within(candidate, storage_root):
            continue
        if candidate.exists():
            return candidate
    return (settings.storage_root / rel).resolve()


def remove_storage_file(relative_path: str) -> int:
    rel = Path(relative_path)
    removed = 0
    for storage_root in _storage_root_candidates():
        candidate = (storage_root / rel).resolve()
        if not _is_within(candidate, storage_root):
            continue
        if candidate.exists() and candidate.is_file():
            candidate.unlink(missing_ok=True)
            removed += 1
    return removed
