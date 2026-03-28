from __future__ import annotations

import re
import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from .config import settings


SAFE_FILENAME = re.compile(r"[^a-zA-Z0-9._-]+")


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
    projects_root = (settings.storage_root / "projects").resolve()
    target = (projects_root / project_id).resolve()
    if projects_root not in target.parents:
        return
    shutil.rmtree(target, ignore_errors=True)


def save_upload(project_id: str, upload: UploadFile) -> Path:
    layout = ensure_project_layout(project_id)
    safe_name = sanitize_filename(upload.filename or "upload.csv")
    destination = layout["uploads"] / f"{uuid4().hex}_{safe_name}"
    with destination.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)
    return destination


def relative_to_storage(path: Path) -> str:
    return str(path.resolve().relative_to(settings.storage_root))


def absolute_from_storage(relative_path: str) -> Path:
    return (settings.storage_root / relative_path).resolve()
