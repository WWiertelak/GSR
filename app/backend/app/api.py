from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .models import AnalysisRun, Dataset, Project, Segment
from .parser import ParseError, load_esense_csv
from .pipeline import (
    PipelineError,
    build_segment_export_rows,
    compute_correlations,
    compute_trends,
    run_pipeline,
    serialize_consensus_chart,
    serialize_decimated_traces,
    serialize_preview,
    serialize_signal_diagnostics,
)
from .schemas import (
    AnalysisRunOut,
    CorrelationRequest,
    DatasetOut,
    DatasetUpdate,
    ExportResponse,
    ExportSegmentsRequest,
    PipelineConfig,
    PipelineRequest,
    ProjectCreate,
    ProjectDetails,
    ProjectOut,
    ProjectUpdate,
    SaveVersionRequest,
    SegmentRequest,
    TrendRequest,
)
from .storage import absolute_from_storage, delete_project_layout, ensure_project_layout, relative_to_storage, save_upload

router = APIRouter()
PIPELINE_SIGNATURE_VERSION = 2
PIPELINE_ALGO_VERSION = "pipeline_stage_artifact_v2"
STAGE_ARTIFACT_VERSIONS: dict[str, int] = {
    "preview": 2,
    "segment": 10,
    "correlations": 2,
    "trends": 2,
    "export_segments_csv": 2,
}


def _default_pipeline_config() -> dict[str, Any]:
    return PipelineConfig().model_dump()


def _get_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


def _resolve_config(project: Project, request_config: PipelineConfig | None) -> PipelineConfig:
    if request_config is not None:
        return request_config
    stored = project.pipeline_config or {}
    return PipelineConfig(**stored)


def _resolve_datasets(db: Session, project_id: str, dataset_aliases: list[str] | None) -> list[Dataset]:
    datasets = db.scalars(select(Dataset).where(Dataset.project_id == project_id).order_by(Dataset.created_at)).all()
    if not datasets:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Project has no uploaded datasets")

    if dataset_aliases:
        by_alias = {dataset.alias: dataset for dataset in datasets}
        missing = [alias for alias in dataset_aliases if alias not in by_alias]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown aliases for this project: {', '.join(missing)}",
            )
        return [by_alias[alias] for alias in dataset_aliases]

    return datasets


def _require_scaling_enabled(config: PipelineConfig) -> None:
    if not config.scaling_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enable scaling before running segmentation or segment-based analysis",
        )


def _analysis_config_signature(config: PipelineConfig) -> dict[str, Any]:
    return {
        "median_kernel": config.median_kernel,
        "scaling_enabled": config.scaling_enabled,
        "scaling_method": config.scaling_method,
        "segment_width": config.segment_width,
        "cluster_tolerance_seconds": config.cluster_tolerance_seconds,
        "downsample_factor": config.downsample_factor,
        "time_range_from": config.time_range_from,
        "time_range_to": config.time_range_to,
    }


def _dataset_file_signature(datasets: list[Dataset]) -> list[dict[str, Any]]:
    signatures: list[dict[str, Any]] = []
    for dataset in datasets:
        dataset_path = absolute_from_storage(dataset.stored_path)
        file_size: int | None = None
        file_mtime_ns: int | None = None
        try:
            stat = dataset_path.stat()
            file_size = int(stat.st_size)
            file_mtime_ns = int(stat.st_mtime_ns)
        except OSError:
            pass

        signatures.append(
            {
                "id": dataset.id,
                "alias": dataset.alias,
                "stored_path": dataset.stored_path,
                "file_size": file_size,
                "file_mtime_ns": file_mtime_ns,
            }
        )
    return signatures


def _stage_artifact_params(
    stage: str,
    config: PipelineConfig,
    datasets: list[Dataset],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "signature_version": PIPELINE_SIGNATURE_VERSION,
        "artifact_version": STAGE_ARTIFACT_VERSIONS.get(stage, 1),
        "algo_version": PIPELINE_ALGO_VERSION,
        "stage": stage,
        "config": _analysis_config_signature(config),
        "datasets": _dataset_file_signature(datasets),
    }
    if extra:
        params["extra"] = extra
    signature_raw = json.dumps(params, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    params["signature_hash"] = hashlib.sha256(signature_raw.encode("utf-8")).hexdigest()
    return params


def _load_json_artifact(relative_path: str | None) -> dict[str, Any] | None:
    if not relative_path:
        return None
    artifact_path = absolute_from_storage(relative_path)
    if not artifact_path.exists():
        return None
    try:
        return json.loads(artifact_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _store_json_artifact(project_id: str, stage: str, run_id: str, payload: dict[str, Any]) -> str:
    layout = ensure_project_layout(project_id)
    artifact_path = layout["artifacts"] / f"{stage}_{run_id}.json"
    artifact_path.write_text(json.dumps(payload), encoding="utf-8")
    return relative_to_storage(artifact_path)


def _find_saved_json_run(
    db: Session,
    project_id: str,
    *,
    kind: str,
    artifact_params: dict[str, Any],
) -> tuple[AnalysisRun, dict[str, Any]] | None:
    runs = db.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.project_id == project_id, AnalysisRun.kind == kind)
        .order_by(AnalysisRun.created_at.desc())
    ).all()

    for run in runs:
        if run.params != artifact_params:
            continue
        payload = _load_json_artifact(run.artifact_path)
        if payload is None:
            continue
        return run, payload

    return None


def _find_saved_file_run(
    db: Session,
    project_id: str,
    *,
    kind: str,
    artifact_params: dict[str, Any],
) -> AnalysisRun | None:
    runs = db.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.project_id == project_id, AnalysisRun.kind == kind)
        .order_by(AnalysisRun.created_at.desc())
    ).all()
    for run in runs:
        if run.params != artifact_params:
            continue
        if not run.artifact_path:
            continue
        if absolute_from_storage(run.artifact_path).exists():
            return run
    return None


def _get_dataset(db: Session, project_id: str, dataset_id: str) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None or dataset.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    return dataset


def _dataset_paths(datasets: list[Dataset]) -> dict[str, Path]:
    return {dataset.alias: absolute_from_storage(dataset.stored_path) for dataset in datasets}


def _create_run(
    db: Session,
    project_id: str,
    kind: str,
    params: dict[str, Any],
    result_summary: dict[str, Any],
    artifact_path: str | None = None,
) -> AnalysisRun:
    run = AnalysisRun(
        project_id=project_id,
        kind=kind,
        params=params,
        result_summary=result_summary,
        artifact_path=artifact_path,
    )
    db.add(run)
    db.flush()
    return run


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    project = Project(
        name=payload.name,
        description=payload.description,
        ui_language=payload.ui_language,
        pipeline_config=(payload.pipeline_config.model_dump() if payload.pipeline_config else _default_pipeline_config()),
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    ensure_project_layout(project.id)
    return project


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)) -> list[Project]:
    return db.scalars(select(Project).order_by(Project.created_at.desc())).all()


@router.get("/projects/{project_id}", response_model=ProjectDetails)
def get_project(project_id: str, db: Session = Depends(get_db)) -> Project:
    project = _get_project(db, project_id)
    _ = project.datasets
    return project


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, payload: ProjectUpdate, db: Session = Depends(get_db)) -> Project:
    project = _get_project(db, project_id)

    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description
    if payload.ui_language is not None:
        project.ui_language = payload.ui_language
    if payload.pipeline_config is not None:
        project.pipeline_config = payload.pipeline_config.model_dump()

    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_project(project_id: str, db: Session = Depends(get_db)) -> Response:
    project = _get_project(db, project_id)
    db.delete(project)
    db.commit()
    delete_project_layout(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/projects/{project_id}/save-version", response_model=AnalysisRunOut)
def save_version(project_id: str, payload: SaveVersionRequest, db: Session = Depends(get_db)) -> AnalysisRun:
    project = _get_project(db, project_id)
    run = _create_run(
        db,
        project_id,
        kind="manual_save",
        params={"note": payload.note},
        result_summary={"pipeline_config": project.pipeline_config},
    )
    db.commit()
    db.refresh(run)
    return run


@router.post("/projects/{project_id}/datasets/upload", response_model=list[DatasetOut])
def upload_datasets(
    project_id: str,
    files: list[UploadFile] = File(...),
    aliases: str = Form(...),
    db: Session = Depends(get_db),
) -> list[Dataset]:
    project = _get_project(db, project_id)
    existing = db.scalars(select(Dataset).where(Dataset.project_id == project_id)).all()
    if len(existing) + len(files) > 7:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum 7 datasets per project")

    try:
        parsed_aliases = json.loads(aliases)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="aliases must be a JSON array") from exc

    if not isinstance(parsed_aliases, list) or not all(isinstance(alias, str) for alias in parsed_aliases):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="aliases must be a list of strings")
    if len(parsed_aliases) != len(files):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="files and aliases length mismatch")

    normalized_aliases = [alias.strip() for alias in parsed_aliases]
    if any(not alias for alias in normalized_aliases):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Alias cannot be empty")

    existing_aliases = {dataset.alias for dataset in existing}
    duplicates = [alias for alias in normalized_aliases if normalized_aliases.count(alias) > 1]
    if duplicates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate aliases in request")
    if existing_aliases.intersection(normalized_aliases):
        clash = sorted(existing_aliases.intersection(normalized_aliases))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Aliases already exist in project: {', '.join(clash)}",
        )

    created: list[Dataset] = []
    saved_paths: list[Path] = []
    try:
        for upload, alias in zip(files, normalized_aliases, strict=True):
            saved_path = save_upload(project.id, upload)
            saved_paths.append(saved_path)

            try:
                _, metadata = load_esense_csv(saved_path)
            except ParseError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

            dataset = Dataset(
                project_id=project.id,
                alias=alias,
                original_filename=upload.filename or alias,
                stored_path=relative_to_storage(saved_path),
                parsed_metadata=metadata,
            )
            db.add(dataset)
            created.append(dataset)

        db.commit()
        for dataset in created:
            db.refresh(dataset)
        return created
    except HTTPException:
        db.rollback()
        for path in saved_paths:
            path.unlink(missing_ok=True)
        raise
    except IntegrityError as exc:
        db.rollback()
        for path in saved_paths:
            path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not save datasets") from exc


@router.patch("/projects/{project_id}/datasets/{dataset_id}", response_model=DatasetOut)
def update_dataset(
    project_id: str,
    dataset_id: str,
    payload: DatasetUpdate,
    db: Session = Depends(get_db),
) -> Dataset:
    project = _get_project(db, project_id)
    dataset = _get_dataset(db, project_id, dataset_id)
    next_alias = payload.alias.strip()
    if not next_alias:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Alias cannot be empty")

    previous_alias = dataset.alias
    if previous_alias == next_alias:
        return dataset

    dataset.alias = next_alias
    config = _resolve_config(project, None).model_dump()
    signal_colors = dict(config.get("signal_colors", {}))
    if previous_alias in signal_colors:
        signal_colors[next_alias] = signal_colors.pop(previous_alias)
    config["signal_colors"] = signal_colors
    project.pipeline_config = config

    db.add(dataset)
    db.add(project)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Alias already exists in this project") from exc

    db.refresh(dataset)
    return dataset


@router.delete(
    "/projects/{project_id}/datasets/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_dataset(project_id: str, dataset_id: str, db: Session = Depends(get_db)) -> Response:
    project = _get_project(db, project_id)
    dataset = _get_dataset(db, project_id, dataset_id)
    dataset_alias = dataset.alias
    dataset_path = absolute_from_storage(dataset.stored_path)

    config = _resolve_config(project, None).model_dump()
    signal_colors = dict(config.get("signal_colors", {}))
    signal_colors.pop(dataset_alias, None)
    config["signal_colors"] = signal_colors
    project.pipeline_config = config

    db.delete(dataset)
    db.add(project)
    db.commit()

    dataset_path.unlink(missing_ok=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/projects/{project_id}/pipeline/preview")
def pipeline_preview(project_id: str, payload: PipelineRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = _get_project(db, project_id)
    datasets = _resolve_datasets(db, project.id, payload.dataset_aliases)
    config = _resolve_config(project, payload.config)
    artifact_params = _stage_artifact_params("preview", config, datasets)

    saved = _find_saved_json_run(db, project.id, kind="preview", artifact_params=artifact_params)
    if saved is not None:
        _, saved_payload = saved
        project.pipeline_config = config.model_dump()
        db.add(project)
        db.commit()
        return {
            "project_id": project.id,
            "config": config.model_dump(),
            **saved_payload,
        }

    try:
        result = run_pipeline(_dataset_paths(datasets), config)
    except PipelineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    preview_payload = serialize_preview(result)
    run = _create_run(
        db,
        project.id,
        kind="preview",
        params=artifact_params,
        result_summary={
            "dataset_count": len(result.aliases),
            "range": preview_payload.get("range", {}),
        },
    )
    run.artifact_path = _store_json_artifact(project.id, "preview", run.id, preview_payload)
    db.add(run)

    project.pipeline_config = config.model_dump()
    db.add(project)
    db.commit()
    db.refresh(run)

    return {
        "project_id": project.id,
        "config": config.model_dump(),
        **preview_payload,
    }


@router.post("/projects/{project_id}/analysis/segment")
def segment_analysis(project_id: str, payload: SegmentRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = _get_project(db, project_id)
    datasets = _resolve_datasets(db, project.id, payload.dataset_aliases)
    config = _resolve_config(project, payload.config)
    _require_scaling_enabled(config)
    artifact_params = _stage_artifact_params("segment", config, datasets)

    saved = _find_saved_json_run(db, project.id, kind="segment", artifact_params=artifact_params)
    if saved is not None:
        saved_run, saved_payload = saved
        return {
            "run": AnalysisRunOut.model_validate(saved_run).model_dump(),
            **saved_payload,
        }

    try:
        result = run_pipeline(_dataset_paths(datasets), config)
    except PipelineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    response_payload = {
        "used_downsample_factor": result.used_downsample_factor,
        "segments": result.segments,
        "breakpoints": result.breakpoints,
        "traces": serialize_decimated_traces(result),
        "signal_diagnostics": serialize_signal_diagnostics(result),
        "consensus_chart": serialize_consensus_chart(result),
    }

    run = _create_run(
        db,
        project.id,
        kind="segment",
        params=artifact_params,
        result_summary={
            "segment_count": len(result.segments),
            "breakpoints": result.breakpoints,
            "used_downsample_factor": result.used_downsample_factor,
        },
    )
    run.artifact_path = _store_json_artifact(project.id, "segment", run.id, response_payload)
    db.add(run)

    for segment in result.segments:
        db.add(
            Segment(
                analysis_run_id=run.id,
                project_id=project.id,
                segment_no=segment["segment_no"],
                start_time=segment["start_time"],
                end_time=segment["end_time"],
                start_relative=segment["start_relative"],
                end_relative=segment["end_relative"],
                start_index=segment["start_index"],
                end_index=segment["end_index"],
            )
        )

    db.commit()
    db.refresh(run)

    return {
        "run": AnalysisRunOut.model_validate(run).model_dump(),
        **response_payload,
    }


@router.post("/projects/{project_id}/analysis/correlations")
def correlations(project_id: str, payload: CorrelationRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = _get_project(db, project_id)
    datasets = _resolve_datasets(db, project.id, payload.dataset_aliases)
    config = _resolve_config(project, payload.config)
    _require_scaling_enabled(config)
    artifact_params = _stage_artifact_params("correlations", config, datasets)

    saved = _find_saved_json_run(db, project.id, kind="correlations", artifact_params=artifact_params)
    if saved is not None:
        saved_run, saved_payload = saved
        return {
            "run": AnalysisRunOut.model_validate(saved_run).model_dump(),
            **saved_payload,
        }

    try:
        result = run_pipeline(_dataset_paths(datasets), config)
        corr_payload = compute_correlations(result, payload.dataset_aliases)
    except PipelineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    run = _create_run(
        db,
        project.id,
        kind="correlations",
        params=artifact_params,
        result_summary={"segment_count": len(corr_payload["per_segment"])},
    )
    run.artifact_path = _store_json_artifact(project.id, "correlations", run.id, corr_payload)
    db.add(run)
    db.commit()
    db.refresh(run)

    return {
        "run": AnalysisRunOut.model_validate(run).model_dump(),
        **corr_payload,
    }


@router.post("/projects/{project_id}/analysis/trends")
def trends(project_id: str, payload: TrendRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = _get_project(db, project_id)
    datasets = _resolve_datasets(db, project.id, payload.dataset_aliases)
    config = _resolve_config(project, payload.config)
    _require_scaling_enabled(config)
    artifact_params = _stage_artifact_params("trends", config, datasets)

    saved = _find_saved_json_run(db, project.id, kind="trends", artifact_params=artifact_params)
    if saved is not None:
        saved_run, saved_payload = saved
        return {
            "run": AnalysisRunOut.model_validate(saved_run).model_dump(),
            **saved_payload,
        }

    try:
        result = run_pipeline(_dataset_paths(datasets), config)
        trend_payload = compute_trends(result, payload.dataset_aliases)
    except PipelineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    run = _create_run(
        db,
        project.id,
        kind="trends",
        params=artifact_params,
        result_summary={"segment_count": len(trend_payload["segments"])},
    )
    run.artifact_path = _store_json_artifact(project.id, "trends", run.id, trend_payload)
    db.add(run)
    db.commit()
    db.refresh(run)

    return {
        "run": AnalysisRunOut.model_validate(run).model_dump(),
        **trend_payload,
    }


@router.post("/projects/{project_id}/export/segments-csv", response_model=ExportResponse)
def export_segments(project_id: str, payload: ExportSegmentsRequest, db: Session = Depends(get_db)) -> ExportResponse:
    project = _get_project(db, project_id)
    datasets = _resolve_datasets(db, project.id, payload.dataset_aliases)
    config = _resolve_config(project, payload.config)
    _require_scaling_enabled(config)
    normalized_segment_numbers = sorted({int(number) for number in payload.segment_numbers}) if payload.segment_numbers else None
    artifact_params = _stage_artifact_params(
        "export_segments_csv",
        config,
        datasets,
        extra={"segment_numbers": normalized_segment_numbers},
    )

    saved_run = _find_saved_file_run(db, project.id, kind="export_segments_csv", artifact_params=artifact_params)
    if saved_run is not None and saved_run.artifact_path:
        filename = Path(saved_run.artifact_path).name
        row_count = int(saved_run.result_summary.get("row_count", 0) or 0)
        return ExportResponse(
            run=AnalysisRunOut.model_validate(saved_run),
            row_count=row_count,
            filename=filename,
            download_url=f"/projects/{project.id}/exports/{filename}",
        )

    try:
        result = run_pipeline(_dataset_paths(datasets), config)
        rows = build_segment_export_rows(
            result,
            project_id=project.id,
            dataset_aliases=payload.dataset_aliases,
            segment_numbers=normalized_segment_numbers,
        )
    except PipelineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No rows to export for selected segments")

    layout = ensure_project_layout(project.id)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    filename = f"segments_{timestamp}.csv"
    export_path = layout["exports"] / filename

    pd.DataFrame(rows).to_csv(export_path, index=False)

    run = _create_run(
        db,
        project.id,
        kind="export_segments_csv",
        params=artifact_params,
        result_summary={"row_count": len(rows)},
        artifact_path=relative_to_storage(export_path),
    )
    db.commit()
    db.refresh(run)

    return ExportResponse(
        run=AnalysisRunOut.model_validate(run),
        row_count=len(rows),
        filename=filename,
        download_url=f"/projects/{project.id}/exports/{filename}",
    )


@router.get("/projects/{project_id}/exports/{filename}")
def download_export(project_id: str, filename: str, db: Session = Depends(get_db)) -> FileResponse:
    _ = _get_project(db, project_id)
    layout = ensure_project_layout(project_id)
    target = (layout["exports"] / filename).resolve()
    if layout["exports"] not in target.parents or not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export file not found")

    return FileResponse(path=target, filename=filename, media_type="text/csv")
