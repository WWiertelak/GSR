from __future__ import annotations

from pathlib import Path

from app.parser import detect_skiprows, load_esense_csv

from .test_helpers import build_esense_csv


def test_detect_skiprows_and_parse_timestamps(tmp_path: Path) -> None:
    path = tmp_path / "sample_timestamp.csv"
    build_esense_csv(path, time_column="TIMESTAMP", rows=120)

    skiprows = detect_skiprows(path)
    assert skiprows > 0

    frame, metadata = load_esense_csv(path)
    assert len(frame) == metadata["row_count"]
    assert metadata["time_column"] == "TIMESTAMP"
    assert frame["microsiemens"].dtype.kind in {"f", "i"}


def test_parse_polish_time_column(tmp_path: Path) -> None:
    path = tmp_path / "sample_polish.csv"
    build_esense_csv(path, time_column="ZNACZNIKI CZASU", rows=100)

    frame, metadata = load_esense_csv(path)
    assert metadata["time_column"] == "ZNACZNIKI CZASU"
    assert frame["marker"].iloc[5] != "Wstrzymane"
