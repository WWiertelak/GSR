from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import ruptures as rpt
from scipy.signal import decimate, medfilt
from sklearn.preprocessing import MinMaxScaler

from .parser import load_esense_csv
from .schemas import PipelineConfig


@dataclass
class DatasetPipelineState:
    alias: str
    raw: pd.DataFrame
    synced: pd.DataFrame
    clean: pd.DataFrame
    scaled: pd.DataFrame


@dataclass
class PipelineResult:
    aliases: list[str]
    dataset_states: dict[str, DatasetPipelineState]
    merged_scaled: pd.DataFrame
    merged_decimated: pd.DataFrame
    breakpoints: list[int]
    segments: list[dict[str, Any]]
    used_downsample_factor: int


class PipelineError(ValueError):
    pass


def _odd_kernel(value: int, series_len: int) -> int:
    kernel = max(1, int(value))
    if kernel % 2 == 0:
        kernel += 1
    if kernel > series_len:
        kernel = series_len if series_len % 2 == 1 else max(1, series_len - 1)
    return max(1, kernel)


def _sample_points(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    max_points: int | None = None,
) -> list[dict[str, float | str]]:
    if df.empty:
        return []
    if max_points is None or max_points <= 0:
        stride = 1
    else:
        stride = max(1, int(np.ceil(len(df) / max_points)))
    sampled = df.iloc[::stride]
    points: list[dict[str, float | str]] = []
    for _, row in sampled.iterrows():
        x = row[x_col]
        if hasattr(x, "isoformat"):
            x = x.isoformat()  # datetime
        points.append({"x": x, "y": float(row[y_col])})
    return points


def _downsample_factor(preferred: int, signal_len: int) -> int:
    factor = max(1, int(preferred))
    if factor <= 1:
        return 1
    if signal_len < factor * 3:
        return 1
    return factor


def run_pipeline(dataset_files: dict[str, Path], config: PipelineConfig) -> PipelineResult:
    if not dataset_files:
        raise PipelineError("Project has no datasets")
    if len(dataset_files) > 7:
        raise PipelineError("Maximum number of datasets per analysis is 7")

    aliases = list(dataset_files.keys())
    parsed: dict[str, pd.DataFrame] = {}
    for alias, path in dataset_files.items():
        df, _ = load_esense_csv(path)
        parsed[alias] = df

    start_time = max(df["time"].min() for df in parsed.values())
    stop_time = min(df["time"].max() for df in parsed.values())
    if start_time >= stop_time:
        raise PipelineError("Datasets do not overlap in time")

    dataset_states: dict[str, DatasetPipelineState] = {}
    for alias in aliases:
        raw_df = parsed[alias].copy()
        synced = raw_df[(raw_df["time"] >= start_time) & (raw_df["time"] <= stop_time)].reset_index(drop=True)
        if synced.empty:
            raise PipelineError(f"Dataset {alias} is empty after time synchronization")

        synced["relative_time"] = (synced["time"] - synced["time"].iloc[0]).dt.total_seconds() / 60

        values = synced["microsiemens"].to_numpy(dtype=float)
        kernel = _odd_kernel(config.median_kernel, len(values))
        filtered = medfilt(values, kernel_size=kernel) if kernel > 1 else values

        clean = synced.copy()
        clean["microsiemens"] = filtered

        ranged = clean
        if config.time_range_from is not None:
            ranged = ranged[ranged["relative_time"] >= float(config.time_range_from)]
        if config.time_range_to is not None:
            ranged = ranged[ranged["relative_time"] <= float(config.time_range_to)]
        ranged = ranged.reset_index(drop=True)
        if ranged.empty:
            raise PipelineError(f"Dataset {alias} is empty after applying time range")

        scaled = ranged.copy()
        if bool(config.scaling_enabled):
            scaler = MinMaxScaler()
            scaled["microsiemens"] = scaler.fit_transform(scaled[["microsiemens"]]).ravel()
        scaled["relative_time_key"] = scaled["relative_time"].round(3)

        dataset_states[alias] = DatasetPipelineState(
            alias=alias,
            raw=raw_df,
            synced=synced,
            clean=clean,
            scaled=scaled,
        )

    merged: pd.DataFrame | None = None
    for alias in aliases:
        state = dataset_states[alias]
        selected = state.scaled[["relative_time_key", "relative_time", "microsiemens", "marker"]].copy()
        selected = selected.drop_duplicates(subset=["relative_time_key"], keep="first")
        selected = selected.rename(
            columns={
                "microsiemens": f"microsiemens_{alias}",
                "marker": f"marker_{alias}",
                "relative_time": f"relative_time_{alias}",
            }
        )
        if merged is None:
            merged = selected
        else:
            merged = pd.merge(
                merged,
                selected[["relative_time_key", f"microsiemens_{alias}", f"marker_{alias}", f"relative_time_{alias}"]],
                on="relative_time_key",
                how="inner",
            )

    if merged is None or merged.empty:
        raise PipelineError("No overlapping points after merge")

    merged = merged.sort_values("relative_time_key").reset_index(drop=True)
    merged["relative_time"] = merged["relative_time_key"]
    marker_column = f"marker_{aliases[0]}"
    merged["marker"] = merged[marker_column].astype(str)

    signal_columns = [f"microsiemens_{alias}" for alias in aliases]
    preferred_factor = config.downsample_factor if bool(config.scaling_enabled) else 1
    factor = _downsample_factor(preferred_factor, len(merged))

    decimated_signals: dict[str, np.ndarray] = {}
    if factor == 1:
        for alias in aliases:
            decimated_signals[alias] = merged[f"microsiemens_{alias}"].to_numpy(dtype=float)
        decimated_time = merged["relative_time"].to_numpy(dtype=float)
        decimated_marker = merged["marker"].astype(str).to_numpy()
    else:
        for alias in aliases:
            values = merged[f"microsiemens_{alias}"].to_numpy(dtype=float)
            decimated_signals[alias] = decimate(values, factor, zero_phase=True)
        decimated_time = merged["relative_time"].to_numpy(dtype=float)[::factor]
        decimated_marker = merged["marker"].astype(str).to_numpy()[::factor]

    min_len = min(len(decimated_time), len(decimated_marker), *(len(values) for values in decimated_signals.values()))
    if min_len < 2:
        raise PipelineError("Not enough points for segmentation")

    merged_decimated = pd.DataFrame({"time": decimated_time[:min_len], "marker": decimated_marker[:min_len]})
    for alias in aliases:
        merged_decimated[f"microsiemens_{alias}"] = decimated_signals[alias][:min_len]

    width = max(2, int(config.segment_width))
    width = min(width, max(2, len(merged_decimated) - 1))
    X_dec = merged_decimated[signal_columns].to_numpy()

    if len(merged_decimated) < 4:
        breakpoints = [len(merged_decimated)]
    else:
        try:
            algo = rpt.Window(width=width, model="rbf").fit(X_dec)
            raw_breakpoints = algo.predict(pen=max(0.001, float(config.segment_pen)))
        except Exception:
            raw_breakpoints = [len(merged_decimated)]

        breakpoints = sorted({int(np.clip(point, 1, len(merged_decimated))) for point in raw_breakpoints})
        if not breakpoints or breakpoints[-1] != len(merged_decimated):
            breakpoints.append(len(merged_decimated))

    segments: list[dict[str, Any]] = []
    start_idx = 0
    segment_number = 1
    for breakpoint in breakpoints:
        if breakpoint <= start_idx:
            continue
        end_index = breakpoint - 1
        segment = {
            "segment_no": segment_number,
            "start_time": str(merged_decimated["marker"].iloc[start_idx]),
            "end_time": str(merged_decimated["marker"].iloc[end_index]),
            "start_relative": float(merged_decimated["time"].iloc[start_idx]),
            "end_relative": float(merged_decimated["time"].iloc[end_index]),
            "start_index": int(start_idx),
            "end_index": int(end_index),
        }
        segments.append(segment)
        start_idx = breakpoint
        segment_number += 1

    return PipelineResult(
        aliases=aliases,
        dataset_states=dataset_states,
        merged_scaled=merged,
        merged_decimated=merged_decimated,
        breakpoints=breakpoints,
        segments=segments,
        used_downsample_factor=factor,
    )


def serialize_preview(result: PipelineResult, max_points: int | None = None) -> dict[str, Any]:
    datasets_payload: list[dict[str, Any]] = []
    for alias in result.aliases:
        state = result.dataset_states[alias]
        datasets_payload.append(
            {
                "alias": alias,
                "raw": _sample_points(state.raw, "time", "microsiemens", max_points),
                "clean": _sample_points(state.clean, "relative_time", "microsiemens", max_points),
                "scaled": _sample_points(state.scaled, "relative_time", "microsiemens", max_points),
            }
        )

    preview_range_from = max(float(state.clean["relative_time"].min()) for state in result.dataset_states.values())
    preview_range_to = min(float(state.clean["relative_time"].max()) for state in result.dataset_states.values())

    return {
        "aliases": result.aliases,
        "datasets": datasets_payload,
        "range": {
            "from": preview_range_from,
            "to": preview_range_to,
        },
    }


def serialize_decimated_traces(result: PipelineResult, max_points: int = 3000) -> list[dict[str, Any]]:
    traces: list[dict[str, Any]] = []
    df = result.merged_decimated
    stride = max(1, int(np.ceil(len(df) / max_points)))
    sampled = df.iloc[::stride]
    for alias in result.aliases:
        column = f"microsiemens_{alias}"
        traces.append(
            {
                "alias": alias,
                "x": sampled["time"].astype(float).tolist(),
                "y": sampled[column].astype(float).tolist(),
            }
        )
    return traces


def _resolve_aliases(all_aliases: list[str], requested_aliases: list[str] | None) -> list[str]:
    if not requested_aliases:
        return all_aliases
    missing = sorted(set(requested_aliases) - set(all_aliases))
    if missing:
        raise PipelineError(f"Unknown aliases requested: {', '.join(missing)}")
    return requested_aliases


def compute_correlations(result: PipelineResult, dataset_aliases: list[str] | None = None) -> dict[str, Any]:
    aliases = _resolve_aliases(result.aliases, dataset_aliases)
    columns = [f"microsiemens_{alias}" for alias in aliases]

    global_corr = result.merged_scaled[columns].corr(method="spearman").fillna(0.0)
    global_matrix = global_corr.to_numpy(dtype=float).tolist()

    per_segment: list[dict[str, Any]] = []
    for segment in result.segments:
        segment_df = result.merged_decimated.iloc[segment["start_index"] : segment["end_index"] + 1]
        if len(segment_df) < 2:
            corr_df = pd.DataFrame(np.eye(len(columns)), columns=columns, index=columns)
        else:
            corr_df = segment_df[columns].corr(method="spearman").fillna(0.0)
        per_segment.append(
            {
                "segment_no": segment["segment_no"],
                "start_time": segment["start_time"],
                "end_time": segment["end_time"],
                "start_relative": segment["start_relative"],
                "end_relative": segment["end_relative"],
                "matrix": corr_df.to_numpy(dtype=float).tolist(),
            }
        )

    return {
        "aliases": aliases,
        "global_matrix": global_matrix,
        "per_segment": per_segment,
    }


def compute_trends(result: PipelineResult, dataset_aliases: list[str] | None = None) -> dict[str, Any]:
    aliases = _resolve_aliases(result.aliases, dataset_aliases)
    segments_payload: list[dict[str, Any]] = []

    for segment in result.segments:
        segment_df = result.merged_decimated.iloc[segment["start_index"] : segment["end_index"] + 1]
        t = np.arange(len(segment_df))
        trends: dict[str, float] = {}
        for alias in aliases:
            column = f"microsiemens_{alias}"
            values = segment_df[column].to_numpy(dtype=float)
            slope = float(np.polyfit(t, values, 1)[0]) if len(values) >= 2 else 0.0
            trends[alias] = slope

        segments_payload.append(
            {
                "segment_no": segment["segment_no"],
                "start_time": segment["start_time"],
                "end_time": segment["end_time"],
                "start_relative": segment["start_relative"],
                "end_relative": segment["end_relative"],
                "trends": trends,
            }
        )

    return {"aliases": aliases, "segments": segments_payload}


def build_segment_export_rows(
    result: PipelineResult,
    project_id: str,
    dataset_aliases: list[str] | None = None,
    segment_numbers: list[int] | None = None,
) -> list[dict[str, Any]]:
    aliases = _resolve_aliases(result.aliases, dataset_aliases)
    selected_segments = result.segments
    if segment_numbers:
        segment_set = set(segment_numbers)
        selected_segments = [segment for segment in selected_segments if segment["segment_no"] in segment_set]

    rows: list[dict[str, Any]] = []
    for segment in selected_segments:
        start_rel = segment["start_relative"]
        end_rel = segment["end_relative"]
        mask = (result.merged_scaled["relative_time"] >= start_rel) & (result.merged_scaled["relative_time"] <= end_rel)

        for alias in aliases:
            column = f"microsiemens_{alias}"
            values = result.merged_scaled.loc[mask, column].dropna()
            if values.empty:
                continue
            description = values.describe(percentiles=[0.25, 0.5, 0.75])
            rows.append(
                {
                    "project_id": project_id,
                    "dataset_alias": alias,
                    "segment_no": segment["segment_no"],
                    "start_time": segment["start_time"],
                    "end_time": segment["end_time"],
                    "count": float(description.get("count", np.nan)),
                    "mean": float(description.get("mean", np.nan)),
                    "std": float(description.get("std", np.nan)),
                    "min": float(description.get("min", np.nan)),
                    "25%": float(description.get("25%", np.nan)),
                    "50%": float(description.get("50%", np.nan)),
                    "75%": float(description.get("75%", np.nan)),
                    "max": float(description.get("max", np.nan)),
                }
            )

    return rows
