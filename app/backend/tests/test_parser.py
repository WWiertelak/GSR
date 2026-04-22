from __future__ import annotations

from pathlib import Path

import pandas as pd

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


def test_reconstructs_subsecond_time_from_second_column(tmp_path: Path) -> None:
    path = tmp_path / "seconds_reconstruction.csv"
    lines = [
        "Device: test;",
        "DESCRIPTION;VALUE",
        *[f"META_{idx};value" for idx in range(28)],
        "STATISTICS;;;;;",
        "SECOND;MICROSIEMENS;TIMESTAMP;SCR;SCR/MIN;MARKER",
        "0.0;8,00;12:00:00:000;0;0;",
        "0.2;8,10;12:00:00;0;0;",
        "0.4;8,20;12:00:00;0;0;",
        "1.0;8,30;12:00:01;0;0;",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")

    frame, _ = load_esense_csv(path)
    base = pd.Timestamp(frame["time"].iloc[0])
    diffs = (frame["time"] - base).dt.total_seconds().round(3).tolist()

    assert diffs[0] == 0.0
    assert diffs[1] == 0.2
    assert diffs[2] == 0.4
    assert diffs[3] == 1.0


def test_loads_windows_encoded_csv_with_micro_sign_in_metadata(tmp_path: Path) -> None:
    path = tmp_path / "windows_encoded.csv"
    lines = [
        "Device: test;",
        "MAXIMUM;25.05 µS",
        "STATISTICS;;;;;",
        "SECOND;MICROSIEMENS;TIMESTAMP;SCR;SCR/MIN;MARKER",
        "0;7,76;11:39:56:124;0;0;",
        "0,2;7,71;11:39:56:324;0;0;",
        "0,4;7,68;11:39:56:524;0;0;",
    ]
    path.write_text("\n".join(lines), encoding="cp1252")

    frame, metadata = load_esense_csv(path)

    assert len(frame) == 3
    assert metadata["row_count"] == 3
    assert metadata["time_column"] == "TIMESTAMP"
    assert str(metadata["encoding"]) in {"cp1250", "cp1252", "latin-1"}
    assert frame["second"].tolist() == [0.0, 0.2, 0.4]
