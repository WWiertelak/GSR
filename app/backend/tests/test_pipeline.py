from __future__ import annotations

from pathlib import Path

import numpy as np

from app.pipeline import build_segment_export_rows, compute_correlations, compute_trends, run_pipeline, serialize_preview
from app.schemas import PipelineConfig

from .test_helpers import build_esense_csv


def test_pipeline_end_to_end(tmp_path: Path) -> None:
    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"
    file_c = tmp_path / "c.csv"

    build_esense_csv(file_a, time_column="TIMESTAMP", rows=240, seed_offset=0.0)
    build_esense_csv(file_b, time_column="ZNACZNIKI CZASU", rows=240, seed_offset=0.7)
    build_esense_csv(file_c, time_column="TIMESTAMP", rows=240, seed_offset=1.3)

    config = PipelineConfig(median_kernel=9, downsample_factor=8, segment_width=5, segment_pen=1.5)
    result = run_pipeline({"A": file_a, "B": file_b, "C": file_c}, config)

    assert result.aliases == ["A", "B", "C"]
    assert len(result.segments) >= 1
    assert result.merged_scaled.shape[0] > 0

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
