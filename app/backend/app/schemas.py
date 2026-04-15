from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class PipelineConfig(BaseModel):
    median_kernel: int = 0
    scaling_enabled: bool = False
    scaling_method: Literal["minmax"] = "minmax"
    clean_filter_physiological_range: bool = True
    clean_filter_zscore: bool = True
    clean_filter_jump: bool = True
    clean_filter_iqr: bool = True
    clean_filter_butterworth: bool = True
    segment_width: int = 30
    segment_k_override: int | None = None
    segment_k_overrides: dict[str, int] = Field(default_factory=dict)
    cluster_tolerance_seconds: float = 15.0
    downsample_interval_seconds: int = 1
    downsample_factor: int = 100
    time_range_from: float | None = None
    time_range_to: float | None = None
    signal_colors: dict[str, str] = Field(default_factory=dict)


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    ui_language: str = "pl,en"
    pipeline_config: PipelineConfig | None = None


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    ui_language: str | None = None
    pipeline_config: PipelineConfig | None = None


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str | None
    ui_language: str
    pipeline_config: dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DatasetOut(BaseModel):
    id: str
    project_id: str
    alias: str
    original_filename: str
    stored_path: str
    parsed_metadata: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class DatasetUpdate(BaseModel):
    alias: str = Field(min_length=1, max_length=120)


class ProjectDetails(ProjectOut):
    datasets: list[DatasetOut]


class SaveVersionRequest(BaseModel):
    note: str | None = None


class PipelineRequest(BaseModel):
    config: PipelineConfig | None = None
    dataset_aliases: list[str] | None = None


class SegmentRequest(PipelineRequest):
    pass


class CorrelationRequest(PipelineRequest):
    pass


class TrendRequest(PipelineRequest):
    pass


class ExportSegmentsRequest(PipelineRequest):
    segment_numbers: list[int] | None = None


class SegmentOut(BaseModel):
    segment_no: int
    start_time: str
    end_time: str
    start_relative: float
    end_relative: float
    start_index: int
    end_index: int


class AnalysisRunOut(BaseModel):
    id: str
    project_id: str
    kind: str
    params: dict[str, Any]
    result_summary: dict[str, Any]
    artifact_path: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ExportResponse(BaseModel):
    run: AnalysisRunOut
    row_count: int
    filename: str
    download_url: str


class ReportChartImage(BaseModel):
    title: str
    data_url: str


class ReportPdfRequest(PipelineRequest):
    project_name: str
    project_description: str | None = None
    ui_language: str | None = None
    generated_at: datetime
    segment_numbers: list[int] | None = None
    preview: dict[str, Any] | None = None
    segments: dict[str, Any] | None = None
    correlations: dict[str, Any] | None = None
    trends: dict[str, Any] | None = None
    chart_images: list[ReportChartImage] = Field(default_factory=list)


class ReportPdfResponse(BaseModel):
    run: AnalysisRunOut
    filename: str
    download_url: str
