from __future__ import annotations

import os
from pathlib import Path


class Settings:
    app_name: str = "GSR Interactive Analyzer API"
    database_url: str
    storage_root: Path
    max_upload_mb: int
    cors_origins: list[str]

    def __init__(self) -> None:
        app_root = Path(__file__).resolve().parents[2]
        default_storage_root = app_root / "storage"
        default_database_url = f"sqlite:///{(default_storage_root / 'gsr.db').as_posix()}"
        self.database_url = os.getenv("DATABASE_URL", default_database_url)
        self.storage_root = Path(os.getenv("STORAGE_ROOT", str(default_storage_root))).resolve()
        self.max_upload_mb = int(os.getenv("MAX_UPLOAD_MB", "100"))
        cors_raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        self.cors_origins = [origin.strip() for origin in cors_raw.split(",") if origin.strip()]


settings = Settings()
settings.storage_root.mkdir(parents=True, exist_ok=True)
