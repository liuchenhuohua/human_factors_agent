import json
import os
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.adapters.decision_package_exporter import (
    DecisionPackageError,
    DecisionPackageExporter,
)
from app.adapters.sqlite_analysis_store import SQLiteAnalysisStore
from app.adapters.sqlite_dataset_store import SQLiteDatasetStore
from app.adapters.sqlite_evidence_store import SQLiteEvidenceStore
from app.adapters.sqlite_experiment_store import SQLiteExperimentStore
from app.adapters.sqlite_preparation_store import SQLitePreparationStore
from app.adapters.sqlite_project_store import SQLiteProjectStore
from app.domain.project import utc_now
from app.domain.recommendation import (
    RecommendationReportContent,
    RecommendationReportReviewRequest,
    RecommendationStatus,
)
from app.domain.workspace import ProjectSummary, ProjectWorkspaceSnapshot
from app.transport.workspace_http import create_workspace_router
from app.workflows.workspace_workflow import ProjectWorkspaceWorkflow
from tests.test_recommendation_workflow import build_recommendation_workflow


def approved_snapshot(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> ProjectWorkspaceSnapshot:
    recommendation_workflow, _, project, _ = build_recommendation_workflow(
        tmp_path,
        clarification_answers,
    )
    report = recommendation_workflow.generate(project.id)
    content = RecommendationReportContent.model_validate(
        report.model_dump(include=set(RecommendationReportContent.model_fields))
    )
    recommendation_workflow.review(
        project.id,
        RecommendationReportReviewRequest(
            content=content,
            status=RecommendationStatus.APPROVED,
            note="批准用于决策包导出测试",
        ),
    )
    database_path = tmp_path / "preparation.db"
    return ProjectWorkspaceSnapshot(
        project=SQLiteProjectStore(database_path).get(project.id),
        evidence=SQLiteEvidenceStore(database_path).get_by_project(project.id),
        experiment_plan=SQLiteExperimentStore(database_path).get_by_project(project.id),
        preparation=SQLitePreparationStore(database_path).get(project.id),
        datasets=SQLiteDatasetStore(database_path).get(project.id),
        analysis=SQLiteAnalysisStore(database_path).get(project.id),
        recommendation_report=recommendation_workflow.get(project.id),
        retrieved_at=utc_now(),
    )


def test_exporter_builds_readable_docx_pdf_and_json(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    snapshot = approved_snapshot(tmp_path, clarification_answers)
    exporter = DecisionPackageExporter()

    docx_content = exporter.build_docx(snapshot)
    pdf_content = exporter.build_pdf(snapshot)
    json_content = exporter.build_json(snapshot)

    document = Document(BytesIO(docx_content))
    assert document.paragraphs[0].text == "人因工程研究决策报告"
    assert "版本与审计清单" in {item.text for item in document.paragraphs}
    assert len(PdfReader(BytesIO(pdf_content)).pages) >= 2
    payload = json.loads(json_content)
    assert payload["export_version"] == "decision-package-v1"
    assert payload["workspace"]["project"]["id"] == str(snapshot.project.id)

    qa_output = os.environ.get("HFA_ARTIFACT_QA_DIR")
    if qa_output:
        output_dir = Path(qa_output)
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "decision-package.docx").write_bytes(docx_content)
        (output_dir / "decision-package.pdf").write_bytes(pdf_content)
        (output_dir / "decision-package.json").write_bytes(json_content)


def test_exporter_rejects_stale_or_incomplete_approval_chain(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    snapshot = approved_snapshot(tmp_path, clarification_answers)
    stale_report = snapshot.recommendation_report.model_copy(
        update={"status": RecommendationStatus.STALE}
    )
    incomplete = snapshot.model_copy(update={"recommendation_report": stale_report})

    with pytest.raises(DecisionPackageError, match="Approve the current"):
        DecisionPackageExporter().build_json(incomplete)


class StubWorkspaceWorkflow:
    def __init__(self, snapshot: ProjectWorkspaceSnapshot) -> None:
        self.snapshot = snapshot

    def list(self) -> list[ProjectSummary]:
        return [
            ProjectSummary(
                id=self.snapshot.project.id,
                name=self.snapshot.project.intake.name,
                stage=self.snapshot.project.stage.value,
                current_step="人因建议",
                completion_percent=100,
                final_report_status="approved",
                updated_at=self.snapshot.retrieved_at,
            )
        ]

    def get(self, project_id):
        if project_id != self.snapshot.project.id:
            raise KeyError(f"Project {project_id} not found")
        return self.snapshot


class StubArtifactWorkflow:
    def __init__(self, artifact) -> None:
        self.artifact = artifact

    def get(self, project_id):
        return self.artifact


class StubProjectWorkflow(StubArtifactWorkflow):
    def list(self):
        return [self.artifact]


def test_workspace_workflow_aggregates_and_summarizes_project(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    snapshot = approved_snapshot(tmp_path, clarification_answers)
    workflow = ProjectWorkspaceWorkflow(
        StubProjectWorkflow(snapshot.project),
        StubArtifactWorkflow(snapshot.evidence),
        StubArtifactWorkflow(snapshot.experiment_plan),
        StubArtifactWorkflow(snapshot.preparation),
        StubArtifactWorkflow(snapshot.datasets),
        StubArtifactWorkflow(snapshot.analysis),
        StubArtifactWorkflow(snapshot.recommendation_report),
    )

    restored = workflow.get(snapshot.project.id)
    assert restored.analysis.result.status.value == "approved"
    summaries = workflow.list()
    assert summaries[0].current_step == "人因建议"
    assert summaries[0].completion_percent == 100


def test_workspace_http_lists_restores_and_exports(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    snapshot = approved_snapshot(tmp_path, clarification_answers)
    app = FastAPI()
    app.include_router(
        create_workspace_router(
            StubWorkspaceWorkflow(snapshot),
            DecisionPackageExporter(),
        ),
        prefix="/api",
    )
    client = TestClient(app)

    listed = client.get("/api/workspaces")
    assert listed.status_code == 200
    assert listed.json()[0]["completion_percent"] == 100
    restored = client.get(f"/api/projects/{snapshot.project.id}/workspace")
    assert restored.status_code == 200
    assert restored.json()["recommendation_report"]["status"] == "approved"

    for extension, content_type in [
        ("docx", DecisionPackageExporter.docx_content_type),
        ("pdf", "application/pdf"),
        ("json", "application/json"),
    ]:
        exported = client.get(
            f"/api/projects/{snapshot.project.id}/decision-package.{extension}"
        )
        assert exported.status_code == 200
        assert content_type in exported.headers["content-type"]
        assert "attachment" in exported.headers["content-disposition"]
