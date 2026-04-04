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
