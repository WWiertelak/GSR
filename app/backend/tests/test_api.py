from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

APP_ROOT = Path(__file__).resolve().parents[2]
STORAGE_ROOT = (APP_ROOT / "storage").resolve()
TEST_STORAGE_ROOT = STORAGE_ROOT / "test_api_storage"
TEST_DATABASE_PATH = STORAGE_ROOT / "test_api.db"

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DATABASE_PATH.as_posix()}"
os.environ["STORAGE_ROOT"] = str(TEST_STORAGE_ROOT)

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AnalysisRun, Project  # noqa: E402

from .test_helpers import build_esense_csv  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    shutil.rmtree(TEST_STORAGE_ROOT, ignore_errors=True)
    TEST_STORAGE_ROOT.mkdir(parents=True, exist_ok=True)


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_full_api_flow(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Demo Project", "description": "pipeline smoke", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"
    build_esense_csv(file_a, time_column="TIMESTAMP", rows=220, seed_offset=0.0)
    build_esense_csv(file_b, time_column="ZNACZNIKI CZASU", rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200
    assert len(upload_response.json()) == 2

    preview_response = client.post(
        f"/projects/{project_id}/pipeline/preview",
        json={"config": {"scaling_enabled": True}},
    )
    assert preview_response.status_code == 200
    preview_payload = preview_response.json()
    assert preview_payload["aliases"] == ["A", "B"]
    assert preview_payload["datasets"]
    assert preview_payload["config"]["scaling_enabled"] is True

    segment_response = client.post(f"/projects/{project_id}/analysis/segment", json={})
    assert segment_response.status_code == 200
    segment_payload = segment_response.json()
    assert segment_payload["segments"]
    assert segment_payload["signal_diagnostics"]

    corr_response = client.post(f"/projects/{project_id}/analysis/correlations", json={})
    assert corr_response.status_code == 200
    corr_payload = corr_response.json()
    assert len(corr_payload["global_matrix"]) == 2

    trend_response = client.post(f"/projects/{project_id}/analysis/trends", json={})
    assert trend_response.status_code == 200
    trend_payload = trend_response.json()
    assert trend_payload["segments"]

    export_response = client.post(f"/projects/{project_id}/export/segments-csv", json={})
    assert export_response.status_code == 200
    export_payload = export_response.json()
    assert export_payload["row_count"] > 0

    download_response = client.get(export_payload["download_url"])
    assert download_response.status_code == 200
    assert "project_id" in download_response.text.splitlines()[0]


def test_preview_accepts_datasets_without_absolute_time_overlap(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Preview Relative Sync", "description": "no absolute overlap", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "relative-a.csv"
    file_b = tmp_path / "relative-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0, start_time="12:00:00:000")
    build_esense_csv(file_b, rows=220, seed_offset=0.4, start_time="16:00:00:000")

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    preview_response = client.post(
        f"/projects/{project_id}/pipeline/preview",
        json={"config": {"scaling_enabled": True}},
    )
    assert preview_response.status_code == 200
    payload = preview_response.json()
    assert payload["aliases"] == ["A", "B"]
    assert payload["range"]["from"] == pytest.approx(0.0)
    assert payload["range"]["to"] > 0.0


def test_segment_analysis_requires_scaling(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Scaling Required", "description": "segment guard", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "a.csv"
    file_b = tmp_path / "b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    segment_response = client.post(f"/projects/{project_id}/analysis/segment", json={})
    assert segment_response.status_code == 400
    assert segment_response.json()["detail"] == "Enable scaling before running segmentation or segment-based analysis"


def test_export_report_pdf_flow(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_render_report_pdf(output_path: Path, payload: dict[str, object]) -> None:
        _ = payload
        output_path.write_bytes(b"%PDF-1.4\n%fake\n")

    monkeypatch.setattr("app.api.render_report_pdf", fake_render_report_pdf)

    project_response = client.post(
        "/projects",
        json={"name": "PDF Project", "description": "pdf export", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "pdf-a.csv"
    file_b = tmp_path / "pdf-b.csv"
    build_esense_csv(file_a, rows=180, seed_offset=0.0)
    build_esense_csv(file_b, rows=180, seed_offset=0.3)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    report_response = client.post(
        f"/projects/{project_id}/export/report-pdf",
        json={
            "config": {"scaling_enabled": True},
            "dataset_aliases": ["A", "B"],
            "project_name": "PDF Project",
            "project_description": "pdf export",
            "ui_language": "pl",
            "generated_at": "2026-01-01T10:00:00Z",
            "preview": {"aliases": ["A", "B"]},
            "segments": {"segments": [{"segment_no": 1}]},
            "correlations": {"aliases": ["A", "B"]},
            "trends": {"segments": [{"segment_no": 1}]},
            "chart_images": [
                {
                    "title": "Chart 1",
                    "data_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO0bEokAAAAASUVORK5CYII=",
                }
            ],
        },
    )
    assert report_response.status_code == 200
    report_payload = report_response.json()
    assert report_payload["filename"].endswith(".pdf")
    assert report_payload["download_url"].endswith(".pdf")

    download_response = client.get(report_payload["download_url"])
    assert download_response.status_code == 200
    assert download_response.headers["content-type"].startswith("application/pdf")
    assert download_response.content.startswith(b"%PDF")


def test_segment_analysis_reuses_cached_artifact(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Saved Project", "description": "segment reuse", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "saved-a.csv"
    file_b = tmp_path / "saved-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    payload = {
        "config": {
            "scaling_enabled": True,
            "segment_width": 5,
        }
    }
    first_response = client.post(f"/projects/{project_id}/analysis/segment", json=payload)
    assert first_response.status_code == 200
    first_payload = first_response.json()

    second_response = client.post(f"/projects/{project_id}/analysis/segment", json=payload)
    assert second_response.status_code == 200
    second_payload = second_response.json()

    assert second_payload["run"]["id"] == first_payload["run"]["id"]
    assert second_payload["segments"] == first_payload["segments"]
    assert second_payload["breakpoints"] == first_payload["breakpoints"]
    assert second_payload["traces"] == first_payload["traces"]
    assert second_payload["signal_diagnostics"] == first_payload["signal_diagnostics"]
    with SessionLocal() as db:
        runs = db.scalars(
            select(AnalysisRun).where(AnalysisRun.project_id == project_id, AnalysisRun.kind == "segment")
        ).all()
    assert len(runs) == 1
    assert runs[0].artifact_path is not None


def test_segment_cache_invalidates_when_manual_k_override_changes(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Segment K Override", "description": "segment cache key", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "segment-k-a.csv"
    file_b = tmp_path / "segment-k-b.csv"
    build_esense_csv(file_a, rows=260, seed_offset=0.0)
    build_esense_csv(file_b, rows=260, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    payload_k3 = {
        "config": {
            "scaling_enabled": True,
            "segment_width": 5,
            "segment_k_overrides": {"A": 3, "B": 3},
        }
    }
    first = client.post(f"/projects/{project_id}/analysis/segment", json=payload_k3)
    assert first.status_code == 200
    first_run_id = first.json()["run"]["id"]

    second = client.post(f"/projects/{project_id}/analysis/segment", json=payload_k3)
    assert second.status_code == 200
    assert second.json()["run"]["id"] == first_run_id

    payload_k12 = {
        "config": {
            "scaling_enabled": True,
            "segment_width": 5,
            "segment_k_overrides": {"A": 12, "B": 3},
        }
    }
    changed = client.post(f"/projects/{project_id}/analysis/segment", json=payload_k12)
    assert changed.status_code == 200
    assert changed.json()["run"]["id"] != first_run_id


def test_segment_traces_match_scaled_preview_samples(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Trace Consistency", "description": "preview vs segment", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "trace-a.csv"
    file_b = tmp_path / "trace-b.csv"
    build_esense_csv(file_a, rows=240, seed_offset=0.0)
    build_esense_csv(file_b, rows=240, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    payload = {
        "config": {
            "scaling_enabled": True,
            "downsample_factor": 8,
        }
    }

    preview_response = client.post(f"/projects/{project_id}/pipeline/preview", json=payload)
    assert preview_response.status_code == 200
    preview_payload = preview_response.json()

    segment_response = client.post(f"/projects/{project_id}/analysis/segment", json=payload)
    assert segment_response.status_code == 200
    segment_payload = segment_response.json()

    preview_by_alias = {dataset["alias"]: dataset["scaled"] for dataset in preview_payload["datasets"]}

    for trace in segment_payload["traces"]:
        expected_points = preview_by_alias[trace["alias"]]
        assert trace["x"] == pytest.approx([float(point["x"]) for point in expected_points])
        assert trace["y"] == pytest.approx([float(point["y"]) for point in expected_points])


def test_preview_reuses_cached_artifact_and_invalidates_on_config_change(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Preview Saved Project", "description": "preview reuse", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "preview-a.csv"
    file_b = tmp_path / "preview-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    first = client.post(
        f"/projects/{project_id}/pipeline/preview",
        json={"config": {"scaling_enabled": True, "median_kernel": 5}},
    )
    assert first.status_code == 200

    second = client.post(
        f"/projects/{project_id}/pipeline/preview",
        json={"config": {"scaling_enabled": True, "median_kernel": 5}},
    )
    assert second.status_code == 200

    with SessionLocal() as db:
        preview_runs = db.scalars(
            select(AnalysisRun).where(AnalysisRun.project_id == project_id, AnalysisRun.kind == "preview")
        ).all()
    assert len(preview_runs) == 1

    changed = client.post(
        f"/projects/{project_id}/pipeline/preview",
        json={"config": {"scaling_enabled": True, "median_kernel": 9}},
    )
    assert changed.status_code == 200
    with SessionLocal() as db:
        preview_runs_after_change = db.scalars(
            select(AnalysisRun).where(AnalysisRun.project_id == project_id, AnalysisRun.kind == "preview")
        ).all()
    assert len(preview_runs_after_change) == 2


def test_preview_cache_invalidates_when_clean_filter_toggle_changes(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Preview Filter Toggle", "description": "preview toggle cache", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "preview-toggle-a.csv"
    file_b = tmp_path / "preview-toggle-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    base_payload = {"config": {"scaling_enabled": True, "clean_filter_iqr": True}}
    first = client.post(f"/projects/{project_id}/pipeline/preview", json=base_payload)
    assert first.status_code == 200
    with SessionLocal() as db:
        preview_runs = db.scalars(
            select(AnalysisRun).where(AnalysisRun.project_id == project_id, AnalysisRun.kind == "preview")
        ).all()
    assert len(preview_runs) == 1
    first_run_id = preview_runs[0].id

    second = client.post(f"/projects/{project_id}/pipeline/preview", json=base_payload)
    assert second.status_code == 200
    with SessionLocal() as db:
        preview_runs_after_reuse = db.scalars(
            select(AnalysisRun).where(AnalysisRun.project_id == project_id, AnalysisRun.kind == "preview")
        ).all()
    assert len(preview_runs_after_reuse) == 1
    assert preview_runs_after_reuse[0].id == first_run_id

    changed_payload = {"config": {"scaling_enabled": True, "clean_filter_iqr": False}}
    changed = client.post(f"/projects/{project_id}/pipeline/preview", json=changed_payload)
    assert changed.status_code == 200
    with SessionLocal() as db:
        preview_runs_after_change = db.scalars(
            select(AnalysisRun).where(AnalysisRun.project_id == project_id, AnalysisRun.kind == "preview")
        ).all()
    assert len(preview_runs_after_change) == 2
    assert preview_runs_after_change[-1].id != first_run_id


def test_correlations_and_trends_reuse_cached_artifacts(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Analysis Saved Project", "description": "analysis reuse", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "analysis-a.csv"
    file_b = tmp_path / "analysis-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    request_payload = {
        "config": {
            "scaling_enabled": True,
            "median_kernel": 5,
            "segment_width": 5,
        }
    }

    corr_first = client.post(f"/projects/{project_id}/analysis/correlations", json=request_payload)
    assert corr_first.status_code == 200
    corr_first_payload = corr_first.json()
    corr_second = client.post(f"/projects/{project_id}/analysis/correlations", json=request_payload)
    assert corr_second.status_code == 200
    corr_second_payload = corr_second.json()
    assert corr_second_payload["run"]["id"] == corr_first_payload["run"]["id"]

    trend_first = client.post(f"/projects/{project_id}/analysis/trends", json=request_payload)
    assert trend_first.status_code == 200
    trend_first_payload = trend_first.json()
    trend_second = client.post(f"/projects/{project_id}/analysis/trends", json=request_payload)
    assert trend_second.status_code == 200
    trend_second_payload = trend_second.json()
    assert trend_second_payload["run"]["id"] == trend_first_payload["run"]["id"]


def test_export_reuses_cached_csv_when_state_is_unchanged(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Export Saved Project", "description": "export reuse", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "export-a.csv"
    file_b = tmp_path / "export-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    payload = {
        "config": {
            "scaling_enabled": True,
            "median_kernel": 5,
            "segment_width": 5,
        }
    }

    first = client.post(f"/projects/{project_id}/export/segments-csv", json=payload)
    assert first.status_code == 200
    first_payload = first.json()

    second = client.post(f"/projects/{project_id}/export/segments-csv", json=payload)
    assert second.status_code == 200
    second_payload = second.json()
    assert second_payload["filename"] == first_payload["filename"]
    assert second_payload["download_url"] == first_payload["download_url"]
    assert second_payload["run"]["id"] == first_payload["run"]["id"]


def test_segment_analysis_persists_selected_pipeline_config(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Persist Config", "description": "config state", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "persist-a.csv"
    file_b = tmp_path / "persist-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    segment_response = client.post(
        f"/projects/{project_id}/analysis/segment",
        json={"config": {"scaling_enabled": True, "median_kernel": 7, "downsample_factor": 64, "segment_width": 5}},
    )
    assert segment_response.status_code == 200

    project_details = client.get(f"/projects/{project_id}")
    assert project_details.status_code == 200
    pipeline_config = project_details.json()["pipeline_config"]
    assert pipeline_config["scaling_enabled"] is True
    assert pipeline_config["median_kernel"] == 7
    assert pipeline_config["downsample_factor"] == 64
    assert pipeline_config["segment_width"] == 5


def test_preview_works_for_legacy_config_without_new_filter_keys(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Legacy Config", "description": "missing filter keys", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "legacy-a.csv"
    file_b = tmp_path / "legacy-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    with SessionLocal() as db:
        project = db.get(Project, project_id)
        assert project is not None
        project.pipeline_config = {
            "median_kernel": 0,
            "scaling_enabled": True,
            "scaling_method": "minmax",
            "segment_width": 30,
            "cluster_tolerance_seconds": 15.0,
            "downsample_factor": 100,
            "time_range_from": None,
            "time_range_to": None,
            "signal_colors": {},
        }
        db.add(project)
        db.commit()

    preview_response = client.post(f"/projects/{project_id}/pipeline/preview", json={})
    assert preview_response.status_code == 200
    preview_payload = preview_response.json()
    assert preview_payload["config"]["clean_filter_physiological_range"] is True
    assert preview_payload["config"]["clean_filter_zscore"] is True
    assert preview_payload["config"]["clean_filter_jump"] is True
    assert preview_payload["config"]["clean_filter_iqr"] is True
    assert preview_payload["config"]["clean_filter_butterworth"] is True
    assert "cleaning_summary" in preview_payload


def test_downstream_analysis_invalidates_when_upstream_stage_changes(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Invalidate Chain", "description": "upstream changes", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "invalidate-a.csv"
    file_b = tmp_path / "invalidate-b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200

    base_payload = {
        "config": {
            "scaling_enabled": True,
            "median_kernel": 5,
            "downsample_factor": 100,
            "segment_width": 5,
        }
    }
    first = client.post(f"/projects/{project_id}/analysis/correlations", json=base_payload)
    assert first.status_code == 200
    first_run_id = first.json()["run"]["id"]

    second = client.post(f"/projects/{project_id}/analysis/correlations", json=base_payload)
    assert second.status_code == 200
    assert second.json()["run"]["id"] == first_run_id

    changed_payload = {
        "config": {
            "scaling_enabled": True,
            "median_kernel": 9,
            "downsample_factor": 100,
            "segment_width": 5,
        }
    }
    changed = client.post(f"/projects/{project_id}/analysis/correlations", json=changed_payload)
    assert changed.status_code == 200
    assert changed.json()["run"]["id"] != first_run_id


def test_dataset_alias_edit_delete_and_project_delete(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Editable Project", "description": "dataset controls", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "editable-a.csv"
    file_b = tmp_path / "editable-b.csv"
    build_esense_csv(file_a, rows=200, seed_offset=0.1)
    build_esense_csv(file_b, rows=200, seed_offset=0.3)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A", "B"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
            ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200
    datasets = upload_response.json()
    dataset_a_id = next(dataset["id"] for dataset in datasets if dataset["alias"] == "A")
    dataset_b_id = next(dataset["id"] for dataset in datasets if dataset["alias"] == "B")

    rename_response = client.patch(
        f"/projects/{project_id}/datasets/{dataset_a_id}",
        json={"alias": "A_RENAMED"},
    )
    assert rename_response.status_code == 200
    assert rename_response.json()["alias"] == "A_RENAMED"

    duplicate_alias_response = client.patch(
        f"/projects/{project_id}/datasets/{dataset_a_id}",
        json={"alias": "B"},
    )
    assert duplicate_alias_response.status_code == 400
    assert duplicate_alias_response.json()["detail"] == "Alias already exists in this project"

    delete_dataset_response = client.delete(f"/projects/{project_id}/datasets/{dataset_b_id}")
    assert delete_dataset_response.status_code == 204

    project_details = client.get(f"/projects/{project_id}")
    assert project_details.status_code == 200
    assert [dataset["alias"] for dataset in project_details.json()["datasets"]] == ["A_RENAMED"]

    delete_project_response = client.delete(f"/projects/{project_id}")
    assert delete_project_response.status_code == 204
    assert client.get(f"/projects/{project_id}").status_code == 404

    project_storage_path = TEST_STORAGE_ROOT / "projects" / project_id
    assert not project_storage_path.exists()


def test_delete_dataset_removes_uploaded_file(client: TestClient, tmp_path: Path) -> None:
    project_response = client.post(
        "/projects",
        json={"name": "Delete Dataset File", "description": "delete removes file", "ui_language": "pl,en"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    file_a = tmp_path / "delete-a.csv"
    build_esense_csv(file_a, rows=120, seed_offset=0.1)

    upload_response = client.post(
        f"/projects/{project_id}/datasets/upload",
        data={"aliases": json.dumps(["A"])},
        files=[
            ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
        ],
    )
    assert upload_response.status_code == 200
    uploaded = upload_response.json()[0]

    stored_path = uploaded["stored_path"]
    absolute = TEST_STORAGE_ROOT / stored_path
    assert absolute.exists()

    delete_response = client.delete(f"/projects/{project_id}/datasets/{uploaded['id']}")
    assert delete_response.status_code == 204
    assert not absolute.exists()


def test_same_filenames_across_projects_do_not_duplicate_signals(client: TestClient, tmp_path: Path) -> None:
    file_a = tmp_path / "same_a.csv"
    file_b = tmp_path / "same_b.csv"
    build_esense_csv(file_a, rows=220, seed_offset=0.0)
    build_esense_csv(file_b, rows=220, seed_offset=0.4)

    project_ids: list[str] = []
    for name in ("Project One", "Project Two"):
        project_response = client.post(
            "/projects",
            json={"name": name, "description": "same file names", "ui_language": "pl,en"},
        )
        assert project_response.status_code == 201
        project_id = project_response.json()["id"]
        project_ids.append(project_id)

        upload_response = client.post(
            f"/projects/{project_id}/datasets/upload",
            data={"aliases": json.dumps(["same_a", "same_b"])},
            files=[
                ("files", (file_a.name, file_a.read_bytes(), "text/csv")),
                ("files", (file_b.name, file_b.read_bytes(), "text/csv")),
            ],
        )
        assert upload_response.status_code == 200

    for project_id in project_ids:
        preview_response = client.post(f"/projects/{project_id}/pipeline/preview", json={"config": {"scaling_enabled": True}})
        assert preview_response.status_code == 200
        preview_payload = preview_response.json()
        assert preview_payload["aliases"] == ["same_a", "same_b"]
        assert len(preview_payload["datasets"]) == 2
        assert sorted(dataset["alias"] for dataset in preview_payload["datasets"]) == ["same_a", "same_b"]
