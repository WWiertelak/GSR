from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SUPPORTED_TIME_COLUMNS = ("ZNACZNIKI CZASU", "TIMESTAMP")


class ParseError(ValueError):
    pass


def detect_skiprows(path: Path, max_scan_lines: int = 80) -> int:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for idx, line in enumerate(handle):
            if idx >= max_scan_lines:
                break
            if "MICROSIEMENS" in line and ";" in line:
                return idx
    raise ParseError(f"Cannot detect data header in file: {path.name}")


def _clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(column).strip() for column in df.columns]
    unnamed_columns = [column for column in df.columns if str(column).startswith("Unnamed")]
    if unnamed_columns:
        df = df.drop(columns=unnamed_columns)
    return df


def load_esense_csv(path: Path) -> tuple[pd.DataFrame, dict[str, object]]:
    skiprows = detect_skiprows(path)
    raw_df = pd.read_csv(path, sep=";", skiprows=skiprows, engine="python")
    raw_df = _clean_columns(raw_df)

    time_column = next((column for column in SUPPORTED_TIME_COLUMNS if column in raw_df.columns), None)
    if time_column is None:
        raise ParseError(
            f"Missing time column in file {path.name}. Expected one of: {', '.join(SUPPORTED_TIME_COLUMNS)}"
        )
    if "MICROSIEMENS" not in raw_df.columns:
        raise ParseError(f"Missing MICROSIEMENS column in file {path.name}")

    marker = raw_df[time_column].astype(str)
    marker = marker.replace({"Wstrzymane": np.nan, "nan": np.nan, "None": np.nan}).ffill()
    time = pd.to_datetime(marker, format="%H:%M:%S:%f", errors="coerce")

    micros = raw_df["MICROSIEMENS"].astype(str).str.replace(",", ".", regex=False).str.replace(" ", "", regex=False)
    micros = pd.to_numeric(micros, errors="coerce")

    second_column = "SEKUNDA" if "SEKUNDA" in raw_df.columns else "SECOND" if "SECOND" in raw_df.columns else None
    if second_column is None:
        second = pd.Series(np.arange(len(raw_df), dtype=float))
    else:
        second = pd.to_numeric(raw_df[second_column], errors="coerce")

    normalized = pd.DataFrame(
        {
            "second": second,
            "marker": marker,
            "time": time,
            "microsiemens": micros,
        }
    )
    normalized = normalized.dropna(subset=["time", "microsiemens"]).reset_index(drop=True)
    normalized = normalized.sort_values("time").reset_index(drop=True)

    if normalized.empty:
        raise ParseError(f"No valid signal rows found in file {path.name}")

    metadata: dict[str, object] = {
        "skiprows": skiprows,
        "time_column": time_column,
        "row_count": int(len(normalized)),
        "time_start": str(normalized["marker"].iloc[0]),
        "time_end": str(normalized["marker"].iloc[-1]),
    }
    return normalized, metadata
