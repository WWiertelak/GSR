from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import ruptures as rpt
try:
    from kneed import KneeLocator
except ImportError:  # pragma: no cover - optional dependency fallback
    KneeLocator = None
from scipy.ndimage import gaussian_filter1d
from scipy.signal import butter, filtfilt, find_peaks, medfilt
from sklearn.preprocessing import MinMaxScaler

from .parser import ParseError, load_esense_csv
from .schemas import PipelineConfig

PHYSIO_MIN_US = 0.5
PHYSIO_MAX_US = 20.0
ZSCORE_THRESHOLD = 3.5
JUMP_SIGMA = 3.5
IQR_FACTOR = 1.5

FILTER_FS = 5.0
FILTER_CUTOFF = 0.05
FILTER_ORDER = 4

MAX_TESTED_BREAKPOINTS = 20


@dataclass
class DatasetPipelineState:
    alias: str
    raw: pd.DataFrame
    synced: pd.DataFrame
    clean: pd.DataFrame
    scaled: pd.DataFrame


@dataclass
class DatasetCleaningSummary:
    alias: str
    synced_points: int
    artifact_rejected_points: int
    outside_time_window_points: int
    in_time_window_points: int


@dataclass
class PipelineCleaningSummaryTotals:
    synced_points: int
    artifact_rejected_points: int
    outside_time_window_points: int
    in_time_window_points: int
    merged_points_before_downsampling: int
    merged_points_after_downsampling: int
    downsampled_points: int


@dataclass
class PipelineResult:
    aliases: list[str]
    dataset_states: dict[str, DatasetPipelineState]
    cleaning_summary_by_alias: dict[str, DatasetCleaningSummary]
    cleaning_summary_totals: PipelineCleaningSummaryTotals
    merged_scaled: pd.DataFrame
    merged_decimated: pd.DataFrame
    alias_diagnostics: dict[str, dict[str, Any]]
    alias_curves: dict[str, np.ndarray]
    consensus_curve: np.ndarray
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
            x = x.isoformat()
        points.append({"x": x, "y": float(row[y_col])})
    return points


def _downsample_factor(preferred: int, signal_len: int) -> int:
    factor = max(1, int(preferred))
    if factor <= 1:
        return 1
    if signal_len < factor * 3:
        return 1
    return factor


def _should_use_legacy_downsample_factor(config: PipelineConfig) -> bool:
    # Backward compatibility mode for projects/clients that only set sample-based factor.
    return (
        "downsample_interval_seconds" not in config.model_fields_set
        and "downsample_factor" in config.model_fields_set
    )


def _resolve_downsample_interval_seconds(config: PipelineConfig) -> float:
    return float(max(1, int(config.downsample_interval_seconds)))


def _equivalent_downsample_factor(source_len: int, downsampled_len: int) -> int:
    if source_len <= 0 or downsampled_len <= 0:
        return 1
    return max(1, int(round(float(source_len) / float(downsampled_len))))


def _downsample_indexes(signal_len: int, factor: int) -> np.ndarray:
    if signal_len <= 0:
        return np.array([], dtype=int)
    if factor <= 1:
        return np.arange(signal_len, dtype=int)

    indexes = np.arange(0, signal_len, factor, dtype=int)
    if indexes.size == 0:
        return np.array([signal_len - 1], dtype=int)
    if int(indexes[-1]) != signal_len - 1:
        indexes = np.append(indexes, signal_len - 1)
    return indexes


def _build_decimated_frame_from_indexes(
    merged: pd.DataFrame,
    aliases: list[str],
    indexes: np.ndarray,
) -> pd.DataFrame:
    merged_decimated = pd.DataFrame(
        {
            "time": merged["relative_time"].iloc[indexes].to_numpy(dtype=float),
            "marker": merged["marker"].iloc[indexes].astype(str).to_numpy(),
        }
    )
    for alias in aliases:
        signal = merged[f"microsiemens_{alias}"].to_numpy(dtype=float)
        merged_decimated[f"microsiemens_{alias}"] = signal[indexes]
    return merged_decimated


def _build_decimated_frame_by_interval(
    merged: pd.DataFrame,
    aliases: list[str],
    interval_seconds: float,
) -> pd.DataFrame:
    if merged.empty:
        return pd.DataFrame(columns=["time", "marker", *[f"microsiemens_{alias}" for alias in aliases]])

    interval_minutes = max(float(interval_seconds), 1e-9) / 60.0
    relative_time = merged["relative_time"].to_numpy(dtype=float)
    anchor = float(relative_time[0])
    # Group points into consecutive fixed-width time buckets.
    bucket = np.floor(((relative_time - anchor) / interval_minutes) + 1e-9).astype(int)

    working = merged[["relative_time", "marker", *[f"microsiemens_{alias}" for alias in aliases]]].copy()
    working["_bucket"] = bucket

    agg_spec: dict[str, str] = {
        "relative_time": "mean",
        "marker": "first",
    }
    for alias in aliases:
        agg_spec[f"microsiemens_{alias}"] = "mean"

    grouped = working.groupby("_bucket", sort=True, as_index=False).agg(agg_spec)
    merged_decimated = pd.DataFrame(
        {
            "time": grouped["relative_time"].to_numpy(dtype=float),
            "marker": grouped["marker"].astype(str).to_numpy(),
        }
    )
    for alias in aliases:
        merged_decimated[f"microsiemens_{alias}"] = grouped[f"microsiemens_{alias}"].to_numpy(dtype=float)

    return merged_decimated


def _detect_outlier_masks_pilot(values: np.ndarray) -> dict[str, np.ndarray]:
    finite = np.isfinite(values)
    invalid_mask = ~finite

    if not finite.any():
        false_mask = np.zeros_like(values, dtype=bool)
        return {
            "invalid": invalid_mask,
            "physical": false_mask,
            "zscore": false_mask,
            "jump": false_mask,
            "iqr": false_mask,
        }

    # Physical range for GSR in microsiemens.
    physical_mask = finite & ((values < PHYSIO_MIN_US) | (values > PHYSIO_MAX_US))

    finite_values = values[finite]
    mean = float(np.mean(finite_values))
    std = float(np.std(finite_values))
    if std > 1e-9:
        zscore_mask = finite & (np.abs((values - mean) / std) > ZSCORE_THRESHOLD)
    else:
        zscore_mask = np.zeros_like(values, dtype=bool)

    # Jump detection on first-order differences.
    diff = np.diff(np.where(finite, values, np.nan), prepend=np.nan)
    abs_diff = np.abs(diff)
    valid_diff = np.isfinite(abs_diff)
    if valid_diff.any():
        diff_mean = float(np.mean(abs_diff[valid_diff]))
        diff_std = float(np.std(abs_diff[valid_diff]))
        jump_threshold = diff_mean + JUMP_SIGMA * diff_std
        jump_mask = valid_diff & (abs_diff > jump_threshold)
    else:
        jump_mask = np.zeros_like(values, dtype=bool)

    if finite_values.size >= 4:
        q1, q3 = np.percentile(finite_values, [25, 75])
        iqr = q3 - q1
        low = q1 - IQR_FACTOR * iqr
        high = q3 + IQR_FACTOR * iqr
        iqr_mask = finite & ((values < low) | (values > high))
    else:
        iqr_mask = np.zeros_like(values, dtype=bool)

    return {
        "invalid": invalid_mask,
        "physical": physical_mask,
        "zscore": zscore_mask,
        "jump": jump_mask,
        "iqr": iqr_mask,
    }


def _detect_outliers_pilot(values: np.ndarray, config: PipelineConfig | None = None) -> np.ndarray:
    masks = _detect_outlier_masks_pilot(values)
    invalid_mask = masks["invalid"]

    if config is None:
        return invalid_mask | masks["physical"] | masks["zscore"] | masks["jump"] | masks["iqr"]

    outlier_mask = invalid_mask.copy()
    if bool(config.clean_filter_physiological_range):
        outlier_mask |= masks["physical"]
    if bool(config.clean_filter_zscore):
        outlier_mask |= masks["zscore"]
    if bool(config.clean_filter_jump):
        outlier_mask |= masks["jump"]
    if bool(config.clean_filter_iqr):
        outlier_mask |= masks["iqr"]
    return outlier_mask


def _pilot_clean_signal(values: np.ndarray, config: PipelineConfig) -> tuple[np.ndarray, int]:
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return values, 0

    outliers = _detect_outliers_pilot(values, config=config)
    artifact_rejected_points = int(np.count_nonzero(outliers))
    cleaned = values.copy()
    cleaned[outliers] = np.nan

    series = pd.Series(cleaned)
    series = series.interpolate(method="linear", limit_direction="both")
    if series.isna().any():
        finite_original = values[np.isfinite(values)]
        fallback = float(np.median(finite_original)) if finite_original.size else 0.0
        series = series.ffill().bfill().fillna(fallback)
    cleaned = series.to_numpy(dtype=float)

    normalized_cutoff = FILTER_CUTOFF / (FILTER_FS / 2.0)
    if bool(config.clean_filter_butterworth) and 0.0 < normalized_cutoff < 1.0 and cleaned.size >= 16:
        b, a = butter(FILTER_ORDER, normalized_cutoff, btype="low", analog=False)
        padlen = 3 * (max(len(a), len(b)) - 1)
        if cleaned.size > padlen:
            try:
                cleaned = filtfilt(b, a, cleaned)
            except ValueError:
                pass

    if config.median_kernel > 0:
        kernel = _odd_kernel(config.median_kernel, len(cleaned))
        if kernel > 1:
            cleaned = medfilt(cleaned, kernel_size=kernel)

    return cleaned, artifact_rejected_points


def _estimate_step_seconds(time_minutes: np.ndarray) -> float:
    if len(time_minutes) < 2:
        return 0.2
    diffs = np.diff(time_minutes) * 60.0
    positive = diffs[np.isfinite(diffs) & (diffs > 0)]
    if positive.size == 0:
        return 0.2
    return float(np.median(positive))


def _estimate_step_minutes(relative_time_minutes: np.ndarray) -> float:
    if len(relative_time_minutes) < 2:
        return 0.2 / 60.0
    diffs = np.diff(relative_time_minutes)
    positive = diffs[np.isfinite(diffs) & (diffs > 0)]
    if positive.size == 0:
        return 0.2 / 60.0
    return float(np.median(positive))


def _change_intensity_curve(signal: np.ndarray, window_samples: int) -> np.ndarray:
    signal = np.asarray(signal, dtype=float)
    n = signal.size
    if n == 0:
        return signal

    window = max(1, int(window_samples))
    cumsum = np.concatenate([[0.0], np.cumsum(signal)])
    cumsum_sq = np.concatenate([[0.0], np.cumsum(signal * signal)])

    raw = np.zeros(n, dtype=float)

    for idx in range(n):
        left_start = max(0, idx - window)
        left_end = idx
        right_start = idx
        right_end = min(n, idx + window)

        left_count = left_end - left_start
        right_count = right_end - right_start

        if left_count <= 0:
            left_mean = signal[idx]
            left_std = 0.0
        else:
            left_sum = cumsum[left_end] - cumsum[left_start]
            left_sq_sum = cumsum_sq[left_end] - cumsum_sq[left_start]
            left_mean = left_sum / left_count
            left_var = max(0.0, (left_sq_sum / left_count) - left_mean**2)
            left_std = float(np.sqrt(left_var))

        if right_count <= 0:
            right_mean = signal[idx]
            right_std = 0.0
        else:
            right_sum = cumsum[right_end] - cumsum[right_start]
            right_sq_sum = cumsum_sq[right_end] - cumsum_sq[right_start]
            right_mean = right_sum / right_count
            right_var = max(0.0, (right_sq_sum / right_count) - right_mean**2)
            right_std = float(np.sqrt(right_var))

        raw[idx] = abs(right_mean - left_mean) + 0.5 * abs(right_std - left_std)

    p95 = float(np.percentile(raw, 95)) if np.isfinite(raw).any() else 0.0
    if p95 > 1e-12:
        raw = raw / p95

    return np.clip(raw, 0.0, None)


def _smooth_curve(curve: np.ndarray, sigma_seconds: float, step_seconds: float) -> np.ndarray:
    if curve.size == 0:
        return curve
    sigma_samples = max(1.0, float(sigma_seconds) / max(step_seconds, 1e-9))
    return gaussian_filter1d(curve, sigma=sigma_samples, mode="nearest")


def _elbow_k(ks: list[int], costs: list[float]) -> int:
    if len(ks) <= 2:
        return ks[0]

    x = np.asarray(ks, dtype=float)
    y = np.asarray(costs, dtype=float)

    if KneeLocator is not None:
        try:
            locator = KneeLocator(x, y, curve="convex", direction="decreasing")
            if locator.knee is not None:
                knee = float(locator.knee)
                nearest_idx = int(np.argmin(np.abs(x - knee)))
                return int(ks[nearest_idx])
        except Exception:
            pass

    x0, y0 = x[0], y[0]
    x1, y1 = x[-1], y[-1]

    denominator = float(np.hypot(y1 - y0, x1 - x0))
    if denominator <= 1e-12:
        return ks[int(np.argmin(y))]

    distances = np.abs((y1 - y0) * x - (x1 - x0) * y + x1 * y0 - y1 * x0) / denominator
    return ks[int(np.argmax(distances))]


def _compute_k_diagnostics(signal: np.ndarray, window_samples: int, manual_k_override: int | None = None) -> dict[str, Any]:
    signal = np.asarray(signal, dtype=float)
    n = signal.size

    diagnostics: dict[str, Any] = {
        "tested_k": [],
        "costs": [],
        "bics": [],
        "k_elbow": 1,
        "k_bic": 1,
        "selected_k": 1,
        "breakpoints": [],
    }

    if n < 4:
        return diagnostics

    width = max(2, min(int(window_samples), n - 1))

    try:
        algo = rpt.Window(width=width, model="rbf").fit(signal.reshape(-1, 1))
    except Exception:
        return diagnostics

    max_k = min(MAX_TESTED_BREAKPOINTS, max(1, n - 2))

    for k in range(1, max_k + 1):
        try:
            bkps = algo.predict(n_bkps=k)
            cost = float(algo.cost.sum_of_costs(bkps))
        except Exception:
            continue

        safe_cost = max(cost, 1e-12)
        bic = float(n * np.log(safe_cost / n) + k * np.log(n))

        diagnostics["tested_k"].append(k)
        diagnostics["costs"].append(safe_cost)
        diagnostics["bics"].append(bic)

    if not diagnostics["tested_k"]:
        return diagnostics

    ks: list[int] = diagnostics["tested_k"]
    costs: list[float] = diagnostics["costs"]
    bics: list[float] = diagnostics["bics"]

    diagnostics["k_elbow"] = _elbow_k(ks, costs)
    diagnostics["k_bic"] = ks[int(np.argmin(np.asarray(bics, dtype=float)))]

    if manual_k_override is not None and manual_k_override > 0:
        selected_k = int(np.clip(int(manual_k_override), ks[0], ks[-1]))
    else:
        selected_k = diagnostics["k_elbow"]
    diagnostics["selected_k"] = selected_k
    try:
        selected_bkps = algo.predict(n_bkps=selected_k)
    except Exception:
        selected_bkps = [n]

    internal = sorted({int(point) for point in selected_bkps if 1 <= int(point) < n})
    diagnostics["breakpoints"] = internal
    return diagnostics


def _detect_consensus_peaks(
    consensus_curve: np.ndarray,
    step_seconds: float,
    min_peak_distance_seconds: float,
) -> np.ndarray:
    if consensus_curve.size == 0:
        return np.array([], dtype=int)

    distance = max(1, int(np.ceil(min_peak_distance_seconds / max(step_seconds, 1e-9))))
    p75 = float(np.percentile(consensus_curve, 75)) if consensus_curve.size else 0.0
    p60 = float(np.percentile(consensus_curve, 60)) if consensus_curve.size else 0.0
    prominence = max(0.03, 0.35 * p75)

    peaks, _ = find_peaks(consensus_curve, distance=distance, prominence=prominence, height=p60)
    return peaks.astype(int)


def _cluster_breakpoints(
    breakpoints_by_alias: dict[str, list[int]],
    all_aliases: list[str],
    tolerance_samples: int,
) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    for alias, breakpoints in breakpoints_by_alias.items():
        for point in breakpoints:
            points.append({"index": int(point), "alias": alias})

    if not points:
        return []

    points.sort(key=lambda item: item["index"])
    clusters: list[list[dict[str, Any]]] = []

    current: list[dict[str, Any]] = [points[0]]
    centroid = float(points[0]["index"])

    for item in points[1:]:
        if abs(float(item["index"]) - centroid) <= tolerance_samples:
            current.append(item)
            centroid = float(np.mean([entry["index"] for entry in current]))
        else:
            clusters.append(current)
            current = [item]
            centroid = float(item["index"])

    clusters.append(current)

    alias_count = max(1, len(all_aliases))
    payload: list[dict[str, Any]] = []
    for cluster in clusters:
        indexes = [entry["index"] for entry in cluster]
        aliases = sorted({str(entry["alias"]) for entry in cluster})
        payload.append(
            {
                "center": int(round(float(np.mean(indexes)))),
                "indexes": indexes,
                "aliases": aliases,
                "support": float(len(aliases) / alias_count),
            }
        )

    payload.sort(key=lambda item: item["center"])
    return payload


def _filter_breakpoint_clusters(
    clusters: list[dict[str, Any]],
    signal_len: int,
    min_segment_samples: int,
) -> list[dict[str, Any]]:
    if not clusters:
        return []

    min_segment = max(1, int(min_segment_samples))
    accepted: list[dict[str, Any]] = []
    prev = 0

    for cluster in sorted(clusters, key=lambda item: item["center"]):
        boundary = int(cluster["center"])
        if boundary <= 0 or boundary >= signal_len:
            continue
        if boundary - prev < min_segment:
            continue
        accepted.append(cluster)
        prev = boundary

    while accepted and (signal_len - int(accepted[-1]["center"])) < min_segment:
        accepted.pop()

    return accepted


def _build_breakpoint_reasons(
    clusters: list[dict[str, Any]],
    consensus_curve: np.ndarray,
    consensus_peaks: np.ndarray,
    step_seconds: float,
) -> dict[int, dict[str, Any]]:
    reasons: dict[int, dict[str, Any]] = {}
    if consensus_curve.size == 0:
        return reasons

    local_window = max(1, int(np.ceil(10.0 / max(step_seconds, 1e-9))))

    for cluster in clusters:
        boundary = int(cluster["center"])
        idx = int(np.clip(boundary, 0, len(consensus_curve) - 1))

        left = max(0, idx - local_window)
        right = min(len(consensus_curve), idx + local_window + 1)
        local = consensus_curve[left:right]
        local_mean = float(np.mean(local)) if local.size else 0.0
        local_std = float(np.std(local)) if local.size else 0.0
        boundary_cost = float(consensus_curve[idx])
        local_zscore = (boundary_cost - local_mean) / local_std if local_std > 1e-12 else 0.0

        peaks_left = consensus_peaks[consensus_peaks < boundary]
        peaks_right = consensus_peaks[consensus_peaks > boundary]

        left_peak_idx = int(peaks_left[-1]) if peaks_left.size else None
        right_peak_idx = int(peaks_right[0]) if peaks_right.size else None

        left_peak_value = float(consensus_curve[left_peak_idx]) if left_peak_idx is not None else None
        right_peak_value = float(consensus_curve[right_peak_idx]) if right_peak_idx is not None else None

        if len(cluster["aliases"]) >= 2 and cluster["support"] >= 0.66:
            quality = "strong_shared"
        elif len(cluster["aliases"]) >= 2 or cluster["support"] >= 0.5 or local_zscore >= 0.5:
            quality = "moderate_shared"
        else:
            quality = "weak_or_individual"

        reasons[boundary] = {
            "quality": quality,
            "support": float(cluster["support"]),
            "source_aliases": list(cluster["aliases"]),
            "local_zscore": float(local_zscore),
            "evidence": {
                "boundary_cost": boundary_cost,
                "left_peak_index": left_peak_idx,
                "right_peak_index": right_peak_idx,
                "left_peak_value": left_peak_value,
                "right_peak_value": right_peak_value,
                "left_valley_depth": (left_peak_value - boundary_cost) if left_peak_value is not None else None,
                "right_valley_depth": (right_peak_value - boundary_cost) if right_peak_value is not None else None,
            },
        }

    return reasons


def _build_segments(
    merged_decimated: pd.DataFrame,
    breakpoints_with_end: list[int],
    boundary_reasons: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    if merged_decimated.empty:
        return segments

    start_idx = 0
    segment_number = 1
    signal_len = len(merged_decimated)

    for breakpoint in breakpoints_with_end:
        if breakpoint <= start_idx:
            continue
        if breakpoint > signal_len:
            breakpoint = signal_len

        # Keep data slices non-overlapping, but report boundary timestamp
        # as the same instant where the next segment starts.
        end_index = breakpoint - 1
        boundary_display_index = breakpoint if breakpoint < signal_len else signal_len - 1
        reason_boundary_index = int(breakpoint)
        if breakpoint == signal_len and start_idx in boundary_reasons:
            # For the final segment, carry the attribution from the last
            # real breakpoint that opened this segment.
            reason = boundary_reasons[start_idx]
            reason_boundary_index = int(start_idx)
        else:
            reason = boundary_reasons.get(
                breakpoint,
                {
                    "quality": "terminal_boundary" if breakpoint == signal_len else "unclassified",
                    "support": 1.0 if breakpoint == signal_len else 0.0,
                    "source_aliases": [],
                    "local_zscore": 0.0,
                    "evidence": {},
                },
            )

        segment = {
            "segment_no": segment_number,
            "start_time": str(merged_decimated["marker"].iloc[start_idx]),
            "end_time": str(merged_decimated["marker"].iloc[boundary_display_index]),
            "start_relative": float(merged_decimated["time"].iloc[start_idx]),
            "end_relative": float(merged_decimated["time"].iloc[boundary_display_index]),
            "start_index": int(start_idx),
            "end_index": int(end_index),
            "segment_reason": {
                "boundary_index": reason_boundary_index,
                **reason,
            },
        }
        segments.append(segment)

        start_idx = breakpoint
        segment_number += 1

    return segments


def _build_signal_segments(
    merged_decimated: pd.DataFrame,
    breakpoints_with_end: list[int],
) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    if merged_decimated.empty:
        return segments

    start_idx = 0
    segment_number = 1
    signal_len = len(merged_decimated)

    for breakpoint in breakpoints_with_end:
        if breakpoint <= start_idx:
            continue
        if breakpoint > signal_len:
            breakpoint = signal_len

        end_index = breakpoint - 1
        boundary_display_index = breakpoint if breakpoint < signal_len else signal_len - 1
        segments.append(
            {
                "segment_no": segment_number,
                "start_time": str(merged_decimated["marker"].iloc[start_idx]),
                "end_time": str(merged_decimated["marker"].iloc[boundary_display_index]),
                "start_relative": float(merged_decimated["time"].iloc[start_idx]),
                "end_relative": float(merged_decimated["time"].iloc[boundary_display_index]),
                "start_index": int(start_idx),
                "end_index": int(end_index),
            }
        )
        start_idx = breakpoint
        segment_number += 1

    return segments


def run_pipeline(dataset_files: dict[str, Path], config: PipelineConfig) -> PipelineResult:
    if not dataset_files:
        raise PipelineError("Project has no datasets")
    if len(dataset_files) > 7:
        raise PipelineError("Maximum number of datasets per analysis is 7")

    aliases = list(dataset_files.keys())
    parsed: dict[str, pd.DataFrame] = {}
    for alias, path in dataset_files.items():
        try:
            df, _ = load_esense_csv(path)
        except FileNotFoundError as exc:
            raise PipelineError(f"Dataset file for {alias} is missing on disk. Upload it again.") from exc
        except ParseError as exc:
            raise PipelineError(f"Dataset {alias} parse failed: {exc}") from exc
        parsed[alias] = df

    sync_window_start = max(df["time"].min() for df in parsed.values())
    sync_window_stop = min(df["time"].max() for df in parsed.values())
    # Keep strict absolute-time sync when possible, but allow fallback to
    # relative-time alignment for recordings from different sessions.
    use_absolute_time_sync = sync_window_start < sync_window_stop

    dataset_states: dict[str, DatasetPipelineState] = {}
    cleaning_summary_by_alias: dict[str, DatasetCleaningSummary] = {}
    for alias in aliases:
        raw_df = parsed[alias].copy()
        if use_absolute_time_sync:
            synced = raw_df[(raw_df["time"] >= sync_window_start) & (raw_df["time"] <= sync_window_stop)].reset_index(
                drop=True
            )
        else:
            synced = raw_df.reset_index(drop=True)
        if synced.empty:
            raise PipelineError(f"Dataset {alias} is empty after time synchronization")

        synced["relative_time"] = (synced["time"] - synced["time"].iloc[0]).dt.total_seconds() / 60.0

        clean = synced.copy()
        cleaned_values, artifact_rejected_points = _pilot_clean_signal(clean["microsiemens"].to_numpy(dtype=float), config)
        clean["microsiemens"] = cleaned_values

        synced_points = int(len(synced))

        ranged = clean
        if config.time_range_from is not None:
            ranged = ranged[ranged["relative_time"] >= float(config.time_range_from)]
        if config.time_range_to is not None:
            ranged = ranged[ranged["relative_time"] <= float(config.time_range_to)]
        ranged = ranged.reset_index(drop=True)
        if ranged.empty:
            raise PipelineError(f"Dataset {alias} is empty after applying time range")

        in_time_window_points = int(len(ranged))
        outside_time_window_points = max(0, synced_points - in_time_window_points)

        scaled = ranged.copy()
        if bool(config.scaling_enabled):
            scaler = MinMaxScaler()
            scaled["microsiemens"] = scaler.fit_transform(scaled[["microsiemens"]]).ravel()

        dataset_states[alias] = DatasetPipelineState(
            alias=alias,
            raw=raw_df,
            synced=synced,
            clean=clean,
            scaled=scaled,
        )
        cleaning_summary_by_alias[alias] = DatasetCleaningSummary(
            alias=alias,
            synced_points=synced_points,
            artifact_rejected_points=artifact_rejected_points,
            outside_time_window_points=outside_time_window_points,
            in_time_window_points=in_time_window_points,
        )

    alias_step_minutes = {
        alias: _estimate_step_minutes(dataset_states[alias].scaled["relative_time"].to_numpy(dtype=float))
        for alias in aliases
    }

    base_alias = aliases[0]
    merged = (
        dataset_states[base_alias]
        .scaled[["relative_time", "microsiemens", "marker"]]
        .sort_values("relative_time")
        .reset_index(drop=True)
        .rename(columns={"microsiemens": f"microsiemens_{base_alias}"})
    )

    for alias in aliases[1:]:
        state = dataset_states[alias]
        selected = (
            state.scaled[["relative_time", "microsiemens", "marker"]]
            .sort_values("relative_time")
            .reset_index(drop=True)
            .rename(
                columns={
                    "microsiemens": f"microsiemens_{alias}",
                    "marker": f"marker_{alias}",
                }
            )
        )
        tolerance_minutes = max(alias_step_minutes[base_alias], alias_step_minutes[alias]) * 0.51
        tolerance_minutes = max(tolerance_minutes, 1e-6)

        merged = pd.merge_asof(
            merged.sort_values("relative_time"),
            selected,
            on="relative_time",
            direction="nearest",
            tolerance=tolerance_minutes,
        )
        merged = merged.dropna(subset=[f"microsiemens_{alias}"]).reset_index(drop=True)

    if merged.empty:
        raise PipelineError("No overlapping points after merge")

    merged = merged.sort_values("relative_time").reset_index(drop=True)
    merged["relative_time"] = merged["relative_time"].astype(float)
    merged["marker"] = merged["marker"].astype(str)
    merged_points_before_downsampling = int(len(merged))

    if not bool(config.scaling_enabled):
        factor = 1
        downsampled_indexes = _downsample_indexes(len(merged), factor)
        merged_decimated = _build_decimated_frame_from_indexes(merged, aliases, downsampled_indexes)
    elif _should_use_legacy_downsample_factor(config):
        factor = _downsample_factor(config.downsample_factor, len(merged))
        downsampled_indexes = _downsample_indexes(len(merged), factor)
        merged_decimated = _build_decimated_frame_from_indexes(merged, aliases, downsampled_indexes)
    else:
        downsample_interval_seconds = _resolve_downsample_interval_seconds(config)
        merged_decimated = _build_decimated_frame_by_interval(
            merged,
            aliases,
            downsample_interval_seconds,
        )
        factor = _equivalent_downsample_factor(len(merged), len(merged_decimated))
    if len(merged_decimated) < 2:
        raise PipelineError("Not enough points for segmentation")

    merged_points_after_downsampling = int(len(merged_decimated))
    downsampled_points = max(0, merged_points_before_downsampling - merged_points_after_downsampling)

    cleaning_summary_totals = PipelineCleaningSummaryTotals(
        synced_points=sum(summary.synced_points for summary in cleaning_summary_by_alias.values()),
        artifact_rejected_points=sum(summary.artifact_rejected_points for summary in cleaning_summary_by_alias.values()),
        outside_time_window_points=sum(summary.outside_time_window_points for summary in cleaning_summary_by_alias.values()),
        in_time_window_points=sum(summary.in_time_window_points for summary in cleaning_summary_by_alias.values()),
        merged_points_before_downsampling=merged_points_before_downsampling,
        merged_points_after_downsampling=merged_points_after_downsampling,
        downsampled_points=downsampled_points,
    )

    step_seconds = _estimate_step_seconds(merged_decimated["time"].to_numpy(dtype=float))
    segment_width_seconds = float(max(1, int(config.segment_width)))
    window_samples = max(2, int(np.ceil(segment_width_seconds / max(step_seconds, 1e-9))))

    min_peak_distance_seconds = segment_width_seconds
    min_segment_seconds = segment_width_seconds

    alias_breakpoints: dict[str, list[int]] = {}
    alias_curves: dict[str, np.ndarray] = {}
    alias_diagnostics: dict[str, dict[str, Any]] = {}

    sigma_seconds = max(2.0, segment_width_seconds / 2.0)
    segment_k_override = int(config.segment_k_override) if config.segment_k_override is not None else None
    raw_overrides = config.segment_k_overrides or {}
    segment_k_overrides: dict[str, int] = {}
    for alias_key, raw_value in raw_overrides.items():
        try:
            numeric_value = int(raw_value)
        except (TypeError, ValueError):
            continue
        if numeric_value > 0:
            segment_k_overrides[str(alias_key)] = numeric_value

    for alias in aliases:
        signal = merged_decimated[f"microsiemens_{alias}"].to_numpy(dtype=float)
        curve = _change_intensity_curve(signal, window_samples)
        smoothed_curve = _smooth_curve(curve, sigma_seconds=sigma_seconds, step_seconds=step_seconds)
        manual_k_override = segment_k_overrides.get(alias, segment_k_override)
        diagnostics = _compute_k_diagnostics(signal, window_samples, manual_k_override=manual_k_override)

        alias_breakpoints[alias] = diagnostics["breakpoints"]
        alias_curves[alias] = smoothed_curve
        alias_diagnostics[alias] = diagnostics

    if alias_curves:
        consensus_curve = np.max(np.vstack([alias_curves[alias] for alias in aliases]), axis=0)
    else:
        consensus_curve = np.zeros(len(merged_decimated), dtype=float)

    consensus_curve = _smooth_curve(consensus_curve, sigma_seconds=sigma_seconds, step_seconds=step_seconds)
    consensus_peaks = _detect_consensus_peaks(
        consensus_curve,
        step_seconds=step_seconds,
        min_peak_distance_seconds=min_peak_distance_seconds,
    )

    cluster_tolerance_seconds = max(float(config.cluster_tolerance_seconds), segment_width_seconds)
    cluster_tolerance_samples = max(1, int(np.ceil(cluster_tolerance_seconds / max(step_seconds, 1e-9))))
    clusters = _cluster_breakpoints(alias_breakpoints, aliases, tolerance_samples=cluster_tolerance_samples)

    min_segment_samples = max(1, int(np.ceil(min_segment_seconds / max(step_seconds, 1e-9))))
    filtered_clusters = _filter_breakpoint_clusters(
        clusters,
        signal_len=len(merged_decimated),
        min_segment_samples=min_segment_samples,
    )

    boundary_reasons = _build_breakpoint_reasons(
        filtered_clusters,
        consensus_curve=consensus_curve,
        consensus_peaks=consensus_peaks,
        step_seconds=step_seconds,
    )

    internal_breakpoints = [int(cluster["center"]) for cluster in filtered_clusters]
    breakpoints = sorted({*internal_breakpoints, len(merged_decimated)})
    segments = _build_segments(merged_decimated, breakpoints, boundary_reasons)

    return PipelineResult(
        aliases=aliases,
        dataset_states=dataset_states,
        cleaning_summary_by_alias=cleaning_summary_by_alias,
        cleaning_summary_totals=cleaning_summary_totals,
        merged_scaled=merged,
        merged_decimated=merged_decimated,
        alias_diagnostics=alias_diagnostics,
        alias_curves=alias_curves,
        consensus_curve=consensus_curve,
        breakpoints=breakpoints,
        segments=segments,
        used_downsample_factor=factor,
    )


def serialize_preview(result: PipelineResult, max_points: int | None = None) -> dict[str, Any]:
    datasets_payload: list[dict[str, Any]] = []
    for alias in result.aliases:
        state = result.dataset_states[alias]
        scaled_frame = result.merged_decimated[["time", f"microsiemens_{alias}"]].rename(
            columns={"time": "relative_time", f"microsiemens_{alias}": "microsiemens"}
        )
        datasets_payload.append(
            {
                "alias": alias,
                "raw": _sample_points(state.raw, "time", "microsiemens", max_points),
                "clean": _sample_points(state.clean, "relative_time", "microsiemens", max_points),
                # Keep scaled preview visually consistent with analysis traces.
                "scaled": _sample_points(scaled_frame, "relative_time", "microsiemens", max_points),
            }
        )

    per_alias_summary: list[dict[str, Any]] = []
    for alias in result.aliases:
        summary = result.cleaning_summary_by_alias.get(alias)
        if summary is None:
            continue
        per_alias_summary.append(
            {
                "alias": summary.alias,
                "synced_points": int(summary.synced_points),
                "artifact_rejected_points": int(summary.artifact_rejected_points),
                "outside_time_window_points": int(summary.outside_time_window_points),
                "in_time_window_points": int(summary.in_time_window_points),
            }
        )

    totals = result.cleaning_summary_totals

    preview_range_from = max(float(state.clean["relative_time"].min()) for state in result.dataset_states.values())
    preview_range_to = min(float(state.clean["relative_time"].max()) for state in result.dataset_states.values())

    return {
        "aliases": result.aliases,
        "datasets": datasets_payload,
        "range": {
            "from": preview_range_from,
            "to": preview_range_to,
        },
        "cleaning_summary": {
            "per_alias": per_alias_summary,
            "totals": {
                "synced_points": int(totals.synced_points),
                "artifact_rejected_points": int(totals.artifact_rejected_points),
                "outside_time_window_points": int(totals.outside_time_window_points),
                "in_time_window_points": int(totals.in_time_window_points),
                "merged_points_before_downsampling": int(totals.merged_points_before_downsampling),
                "merged_points_after_downsampling": int(totals.merged_points_after_downsampling),
                "downsampled_points": int(totals.downsampled_points),
            },
        },
    }


def serialize_decimated_traces(result: PipelineResult, max_points: int | None = None) -> list[dict[str, Any]]:
    traces: list[dict[str, Any]] = []
    df = result.merged_decimated
    if max_points is None or max_points <= 0:
        stride = 1
    else:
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


def serialize_signal_diagnostics(result: PipelineResult, max_points: int | None = None) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    df = result.merged_decimated
    if df.empty:
        return payload

    if max_points is None or max_points <= 0:
        stride = 1
    else:
        stride = max(1, int(np.ceil(len(df) / max_points)))
    sampled = df.iloc[::stride]

    for alias in result.aliases:
        diagnostics = result.alias_diagnostics.get(alias, {})
        tested_k = [int(value) for value in diagnostics.get("tested_k", [])]
        costs = [float(value) for value in diagnostics.get("costs", [])]
        bics = [float(value) for value in diagnostics.get("bics", [])]
        breakpoints = sorted({int(point) for point in diagnostics.get("breakpoints", []) if 1 <= int(point) < len(df)})
        boundary_times = [float(df["time"].iloc[point]) for point in breakpoints]
        signal_segments = _build_signal_segments(df, [*breakpoints, len(df)])

        payload.append(
            {
                "alias": alias,
                "tested_k": tested_k,
                "costs": costs,
                "bics": bics,
                "k_elbow": int(diagnostics.get("k_elbow", 1)),
                "k_bic": int(diagnostics.get("k_bic", 1)),
                "selected_k": int(diagnostics.get("selected_k", diagnostics.get("k_elbow", 1))),
                "breakpoints": breakpoints,
                "boundary_times": boundary_times,
                "segments": signal_segments,
                "signal": {
                    "x": sampled["time"].astype(float).tolist(),
                    "y": sampled[f"microsiemens_{alias}"].astype(float).tolist(),
                },
            }
        )

    return payload


def serialize_consensus_chart(result: PipelineResult, max_points: int | None = None) -> dict[str, Any]:
    df = result.merged_decimated
    if df.empty:
        return {"x": [], "consensus": [], "per_alias": [], "breakpoint_times": []}

    if max_points is None or max_points <= 0:
        stride = 1
    else:
        stride = max(1, int(np.ceil(len(df) / max_points)))
    sampled_idx = np.arange(0, len(df), stride)

    x = df["time"].to_numpy(dtype=float)[sampled_idx].tolist()

    consensus_sampled = result.consensus_curve[sampled_idx].tolist() if result.consensus_curve.size else []

    per_alias: list[dict[str, Any]] = []
    for alias in result.aliases:
        curve = result.alias_curves.get(alias)
        if curve is not None and curve.size > 0:
            per_alias.append({
                "alias": alias,
                "y": curve[sampled_idx].tolist(),
            })

    internal_bkps = sorted(set(result.breakpoints) - {len(df)})
    breakpoint_times = [float(df["time"].iloc[bp]) for bp in internal_bkps if 0 <= bp < len(df)]

    return {
        "x": x,
        "consensus": consensus_sampled,
        "per_alias": per_alias,
        "breakpoint_times": breakpoint_times,
    }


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
