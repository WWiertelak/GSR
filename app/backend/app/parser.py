from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

SUPPORTED_TIME_COLUMNS = ("ZNACZNIKI CZASU", "TIMESTAMP")
SUPPORTED_CSV_ENCODINGS = ("utf-8", "utf-8-sig", "cp1250", "cp1252", "latin-1")
logger = logging.getLogger(__name__)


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


def _parse_time_column(marker: pd.Series, second: pd.Series | None) -> pd.Series:
    marker = marker.astype(str)
    parsed_with_ms = pd.to_datetime(marker, format="%H:%M:%S:%f", errors="coerce")
    parsed_without_ms = pd.to_datetime(marker, format="%H:%M:%S", errors="coerce")
    parsed = parsed_with_ms.fillna(parsed_without_ms)

    if second is None:
        return parsed

    second_numeric = pd.to_numeric(second, errors="coerce")
    should_reconstruct = parsed_with_ms.isna() & parsed_without_ms.notna() & second_numeric.notna()

    anchor_candidates = parsed_with_ms.notna() & second_numeric.notna()
    if not anchor_candidates.any():
        return parsed

    anchor_index = int(np.flatnonzero(anchor_candidates.to_numpy())[0])
    anchor_time = parsed_with_ms.iloc[anchor_index]
    anchor_second = float(second_numeric.iloc[anchor_index])
    reconstructed = anchor_time + pd.to_timedelta(second_numeric - anchor_second, unit="s")

    return parsed.where(~should_reconstruct, reconstructed)


def _read_csv_with_encoding_fallback(path: Path, skiprows: int) -> tuple[pd.DataFrame, str]:
    for encoding in SUPPORTED_CSV_ENCODINGS:
        try:
            return pd.read_csv(path, sep=";", skiprows=skiprows, engine="python", encoding=encoding), encoding
        except UnicodeDecodeError as exc:
            logger.warning("CSV decode failed for file=%s using encoding=%s: %s", path.name, encoding, exc)

    tried = ", ".join(SUPPORTED_CSV_ENCODINGS)
    raise ParseError(
        f"Could not decode file {path.name}. Supported encodings tried: {tried}. "
        "Save as UTF-8 CSV or contact support."
    )


def load_esense_csv(path: Path) -> tuple[pd.DataFrame, dict[str, object]]:
    skiprows = detect_skiprows(path)
    raw_df, encoding = _read_csv_with_encoding_fallback(path, skiprows)
    raw_df = _clean_columns(raw_df)

    time_column = next((column for column in SUPPORTED_TIME_COLUMNS if column in raw_df.columns), None)
    if time_column is None:
        raise ParseError(
            f"Missing time column in file {path.name}. Expected one of: {', '.join(SUPPORTED_TIME_COLUMNS)}"
        )
    if "MICROSIEMENS" not in raw_df.columns:
        raise ParseError(f"Missing MICROSIEMENS column in file {path.name}")

    second_column = "SEKUNDA" if "SEKUNDA" in raw_df.columns else "SECOND" if "SECOND" in raw_df.columns else None
    second = None
    if second_column:
        second_values = (
            raw_df[second_column].astype(str).str.replace(",", ".", regex=False).str.replace(" ", "", regex=False)
        )
        second = pd.to_numeric(second_values, errors="coerce")

    marker = raw_df[time_column].astype(str)
    marker = marker.replace({"Wstrzymane": np.nan, "nan": np.nan, "None": np.nan}).ffill()
    time = _parse_time_column(marker, second)

    micros = raw_df["MICROSIEMENS"].astype(str).str.replace(",", ".", regex=False).str.replace(" ", "", regex=False)
    micros = pd.to_numeric(micros, errors="coerce")

    if second is None:
        second = pd.Series(np.arange(len(raw_df), dtype=float))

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
        "encoding": encoding,
        "time_column": time_column,
        "row_count": int(len(normalized)),
        "time_start": str(normalized["marker"].iloc[0]),
        "time_end": str(normalized["marker"].iloc[-1]),
    }
    return normalized, metadata
