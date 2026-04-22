from __future__ import annotations

from pathlib import Path

import numpy as np

from app.pipeline import (
    _build_segments,
    build_segment_export_rows,
    compute_correlations,
    compute_trends,
    run_pipeline,
    serialize_preview,
    serialize_signal_diagnostics,
)
from app.schemas import PipelineConfig

from .test_helpers import build_esense_csv


def test_pipeline_end_to_end(tmp_path: Path) -> None:
    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"
    file_c = tmp_path / "c.csv"

    build_esense_csv(file_a, time_column="TIMESTAMP", rows=240, seed_offset=0.0)
    build_esense_csv(file_b, time_column="ZNACZNIKI CZASU", rows=240, seed_offset=0.7)
    build_esense_csv(file_c, time_column="TIMESTAMP", rows=240, seed_offset=1.3)

    config = PipelineConfig(median_kernel=9, downsample_factor=8, segment_width=5)
    result = run_pipeline({"A": file_a, "B": file_b, "C": file_c}, config)

    assert result.aliases == ["A", "B", "C"]
    assert len(result.segments) >= 1
    assert result.merged_scaled.shape[0] > 0
    assert "segment_reason" in result.segments[0]
    assert "quality" in result.segments[0]["segment_reason"]

    corr = compute_correlations(result)
    assert corr["aliases"] == ["A", "B", "C"]
    assert len(corr["global_matrix"]) == 3
    assert {"start_relative", "end_relative"}.issubset(corr["per_segment"][0].keys())

    trends = compute_trends(result)
    assert len(trends["segments"]) == len(result.segments)
    assert {"start_relative", "end_relative"}.issubset(trends["segments"][0].keys())

    rows = build_segment_export_rows(result, project_id="project-1")
    assert rows
    assert {"project_id", "dataset_alias", "segment_no", "mean"}.issubset(rows[0].keys())

    diagnostics = serialize_signal_diagnostics(result)
    assert len(diagnostics) == 3
    assert {"alias", "tested_k", "costs", "bics", "k_elbow", "k_bic", "signal", "segments"}.issubset(
        diagnostics[0].keys()
    )


def test_pipeline_uses_relative_time_fallback_when_datasets_do_not_overlap_absolutely(tmp_path: Path) -> None:
    file_a = tmp_path / "fallback-a.csv"
    file_b = tmp_path / "fallback-b.csv"

    build_esense_csv(file_a, rows=240, seed_offset=0.0, start_time="12:00:00:000")
    build_esense_csv(file_b, rows=240, seed_offset=0.7, start_time="14:30:00:000")

    config = PipelineConfig(scaling_enabled=True, downsample_interval_seconds=1)
    result = run_pipeline({"A": file_a, "B": file_b}, config)

    assert result.aliases == ["A", "B"]
    assert result.merged_scaled.shape[0] > 0
    assert float(result.dataset_states["A"].synced["relative_time"].min()) == 0.0
    assert float(result.dataset_states["B"].synced["relative_time"].min()) == 0.0


def test_pipeline_respects_manual_segment_k_override(tmp_path: Path) -> None:
    file_a = tmp_path / "manual-k-a.csv"
    file_b = tmp_path / "manual-k-b.csv"
    file_c = tmp_path / "manual-k-c.csv"

    build_esense_csv(file_a, rows=360, seed_offset=0.0)
    build_esense_csv(file_b, rows=360, seed_offset=0.6)
    build_esense_csv(file_c, rows=360, seed_offset=1.1)

    manual_overrides = {"A": 12, "B": 7}
    manual_config = PipelineConfig(scaling_enabled=True, segment_width=5, segment_k_overrides=manual_overrides)
    manual_result = run_pipeline({"A": file_a, "B": file_b, "C": file_c}, manual_config)
    manual_diagnostics = serialize_signal_diagnostics(manual_result)

    assert manual_diagnostics
    for entry in manual_diagnostics:
        tested_k = [int(value) for value in entry["tested_k"]]
        assert tested_k
        override = manual_overrides.get(entry["alias"])
        expected_k = min(override, max(tested_k)) if override is not None else entry["k_elbow"]
        assert entry["selected_k"] == expected_k

    auto_config = PipelineConfig(scaling_enabled=True, segment_width=5, segment_k_override=0)
    auto_result = run_pipeline({"A": file_a, "B": file_b, "C": file_c}, auto_config)
    auto_diagnostics = serialize_signal_diagnostics(auto_result)

    for entry in auto_diagnostics:
        assert entry["selected_k"] == entry["k_elbow"]


def test_segment_boundaries_share_same_timestamp_and_last_segment_reaches_end() -> None:
    merged_decimated = np.array([0.0, 20.0, 40.0, 60.0, 80.0], dtype=float)
    df = np.zeros((5, 2), dtype=object)
    df[:, 0] = merged_decimated
    df[:, 1] = [f"t{i}" for i in range(5)]

    import pandas as pd

    frame = pd.DataFrame(df, columns=["time", "marker"])
    frame["time"] = frame["time"].astype(float)

    segments = _build_segments(frame, [2, 4, len(frame)], boundary_reasons={})

    assert len(segments) == 3
    assert segments[0]["end_relative"] == segments[1]["start_relative"]
    assert segments[1]["end_relative"] == segments[2]["start_relative"]
    assert segments[-1]["end_relative"] == float(frame["time"].iloc[-1])
    assert segments[-1]["end_time"] == str(frame["marker"].iloc[-1])


def test_downsampling_preserves_scaled_samples(tmp_path: Path) -> None:
    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"

    build_esense_csv(file_a, rows=240, seed_offset=0.0)
    build_esense_csv(file_b, rows=240, seed_offset=0.5)

    config = PipelineConfig(scaling_enabled=True, downsample_factor=8)
    result = run_pipeline({"A": file_a, "B": file_b}, config)

    assert result.used_downsample_factor == 8

    expected_indexes = list(range(0, len(result.merged_scaled), result.used_downsample_factor))
    if expected_indexes[-1] != len(result.merged_scaled) - 1:
        expected_indexes.append(len(result.merged_scaled) - 1)

    expected = result.merged_scaled.iloc[expected_indexes].reset_index(drop=True)

    np.testing.assert_allclose(
        result.merged_decimated["time"].to_numpy(dtype=float),
        expected["relative_time"].to_numpy(dtype=float),
    )
    assert result.merged_decimated["marker"].astype(str).tolist() == expected["marker"].astype(str).tolist()

    for alias in result.aliases:
        np.testing.assert_allclose(
            result.merged_decimated[f"microsiemens_{alias}"].to_numpy(dtype=float),
            expected[f"microsiemens_{alias}"].to_numpy(dtype=float),
        )


def test_downsampling_interval_seconds_uses_time_based_sampling(tmp_path: Path) -> None:
    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"

    build_esense_csv(file_a, rows=240, seed_offset=0.0)
    build_esense_csv(file_b, rows=240, seed_offset=0.5)

    one_hz = PipelineConfig(scaling_enabled=True, downsample_interval_seconds=1)
    two_seconds = PipelineConfig(scaling_enabled=True, downsample_interval_seconds=2)

    result_1s = run_pipeline({"A": file_a, "B": file_b}, one_hz)
    result_2s = run_pipeline({"A": file_a, "B": file_b}, two_seconds)

    assert result_1s.used_downsample_factor == 5
    assert result_2s.used_downsample_factor == 10


def test_downsampling_interval_aggregates_points_within_time_bucket(tmp_path: Path) -> None:
    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"

    build_esense_csv(file_a, rows=300, seed_offset=0.0)
    build_esense_csv(file_b, rows=300, seed_offset=0.5)

    config = PipelineConfig(scaling_enabled=True, downsample_interval_seconds=2, median_kernel=0)
    result = run_pipeline({"A": file_a, "B": file_b}, config)

    merged = result.merged_scaled
    interval_minutes = 2.0 / 60.0
    base_time = float(merged["relative_time"].iloc[0])
    bucket = np.floor(((merged["relative_time"].to_numpy(dtype=float) - base_time) / interval_minutes) + 1e-9).astype(int)

    expected_time: list[float] = []
    expected_signal: list[float] = []
    for bucket_id in sorted(set(bucket.tolist())):
        mask = bucket == bucket_id
        expected_time.append(float(np.mean(merged.loc[mask, "relative_time"].to_numpy(dtype=float))))
        expected_signal.append(float(np.mean(merged.loc[mask, "microsiemens_A"].to_numpy(dtype=float))))

    np.testing.assert_allclose(result.merged_decimated["time"].to_numpy(dtype=float), np.asarray(expected_time))
    np.testing.assert_allclose(result.merged_decimated["microsiemens_A"].to_numpy(dtype=float), np.asarray(expected_signal))


def test_default_downsample_uses_interval_mode_for_partial_config(tmp_path: Path) -> None:
    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"

    build_esense_csv(file_a, rows=1200, seed_offset=0.0)
    build_esense_csv(file_b, rows=1200, seed_offset=0.5)

    # Simulates API payload that only sets scaling_enabled.
    config = PipelineConfig(scaling_enabled=True)
    result = run_pipeline({"A": file_a, "B": file_b}, config)

    # 1s interval default over 5Hz source should result in ~factor 5.
    assert result.used_downsample_factor == 5


def test_time_range_does_not_recompute_clean_signal_preview(tmp_path: Path) -> None:
    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"

    build_esense_csv(file_a, rows=240, seed_offset=0.0)
    build_esense_csv(file_b, rows=240, seed_offset=0.7)

    base_config = PipelineConfig(median_kernel=9)
    ranged_config = PipelineConfig(median_kernel=9, time_range_from=0.5, time_range_to=0.7)

    full_result = run_pipeline({"A": file_a, "B": file_b}, base_config)
    ranged_result = run_pipeline({"A": file_a, "B": file_b}, ranged_config)

    assert np.allclose(
        full_result.dataset_states["A"].clean["microsiemens"].to_numpy(),
        ranged_result.dataset_states["A"].clean["microsiemens"].to_numpy(),
    )

    full_preview = serialize_preview(full_result)
    ranged_preview = serialize_preview(ranged_result)
    assert full_preview["range"] == ranged_preview["range"]

    assert float(ranged_result.merged_scaled["relative_time"].min()) >= 0.5
    assert float(ranged_result.merged_scaled["relative_time"].max()) <= 0.7


def test_pipeline_replaces_outliers_before_analysis(tmp_path: Path) -> None:
    file_a = tmp_path / "outlier_a.csv"
    file_b = tmp_path / "outlier_b.csv"

    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    lines = file_a.read_text(encoding="utf-8").splitlines()
    data_start_index = next(index for index, line in enumerate(lines) if "MICROSIEMENS" in line and ";" in line) + 1
    outlier_row = data_start_index + 40
    parts = lines[outlier_row].split(";")
    parts[1] = "99,99"
    lines[outlier_row] = ";".join(parts)
    file_a.write_text("\n".join(lines), encoding="utf-8")

    config = PipelineConfig(median_kernel=0, scaling_enabled=False)
    result = run_pipeline({"A": file_a, "B": file_b}, config)

    clean_max = float(result.dataset_states["A"].clean["microsiemens"].max())
    assert clean_max < 20.0


def test_pipeline_can_disable_artifact_filters(tmp_path: Path) -> None:
    file_a = tmp_path / "toggle_a.csv"
    file_b = tmp_path / "toggle_b.csv"

    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    lines = file_a.read_text(encoding="utf-8").splitlines()
    data_start_index = next(index for index, line in enumerate(lines) if "MICROSIEMENS" in line and ";" in line) + 1
    outlier_row = data_start_index + 40
    parts = lines[outlier_row].split(";")
    parts[1] = "99,99"
    lines[outlier_row] = ";".join(parts)
    file_a.write_text("\n".join(lines), encoding="utf-8")

    default_config = PipelineConfig(median_kernel=0, scaling_enabled=False, clean_filter_butterworth=False)
    all_disabled_config = PipelineConfig(
        median_kernel=0,
        scaling_enabled=False,
        clean_filter_physiological_range=False,
        clean_filter_zscore=False,
        clean_filter_jump=False,
        clean_filter_iqr=False,
        clean_filter_butterworth=False,
    )

    default_result = run_pipeline({"A": file_a, "B": file_b}, default_config)
    disabled_result = run_pipeline({"A": file_a, "B": file_b}, all_disabled_config)

    default_artifacts = default_result.cleaning_summary_by_alias["A"].artifact_rejected_points
    disabled_artifacts = disabled_result.cleaning_summary_by_alias["A"].artifact_rejected_points
    assert default_artifacts > disabled_artifacts

    default_max = float(default_result.dataset_states["A"].clean["microsiemens"].max())
    disabled_max = float(disabled_result.dataset_states["A"].clean["microsiemens"].max())
    assert default_max < 20.0
    assert disabled_max > 20.0


def test_preview_serialization_contains_cleaning_summary(tmp_path: Path) -> None:
    file_a = tmp_path / "summary_a.csv"
    file_b = tmp_path / "summary_b.csv"

    build_esense_csv(file_a, rows=240, seed_offset=0.0)
    build_esense_csv(file_b, rows=240, seed_offset=0.5)

    config = PipelineConfig(
        median_kernel=5,
        scaling_enabled=True,
        downsample_factor=8,
        time_range_from=0.4,
        time_range_to=0.9,
    )
    result = run_pipeline({"A": file_a, "B": file_b}, config)
    preview = serialize_preview(result)

    assert "cleaning_summary" in preview
    summary = preview["cleaning_summary"]
    assert {"per_alias", "totals"}.issubset(summary.keys())
    assert len(summary["per_alias"]) == 2

    totals = summary["totals"]
    assert totals["synced_points"] >= totals["in_time_window_points"]
    assert totals["synced_points"] >= totals["outside_time_window_points"]
    assert totals["merged_points_before_downsampling"] >= totals["merged_points_after_downsampling"]
    assert (
        totals["merged_points_before_downsampling"] - totals["merged_points_after_downsampling"]
        == totals["downsampled_points"]
    )
