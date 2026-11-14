from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters.recommendation_generator import RuleBasedRecommendationGenerator
from app.adapters.sqlite_evidence_store import SQLiteEvidenceStore
from app.adapters.sqlite_experiment_store import SQLiteExperimentStore
from app.adapters.sqlite_recommendation_store import SQLiteRecommendationStore
from app.domain.analysis import (
    AnalysisPlanContent,
    AnalysisPlanReviewRequest,
    AnalysisResultReviewRequest,
    AnalysisStatus,
)
from app.domain.recommendation import (
    RecommendationReportContent,
    RecommendationReportReviewRequest,
    RecommendationStatus,
)
from app.transport.recommendation_http import create_recommendation_router
from app.workflows.recommendation_workflow import RecommendationWorkflow
from tests.test_analysis_workflow import build_analysis_workflow


def build_recommendation_workflow(
    tmp_path: Path,
    clarification_answers: dict[str, str],
):
    analysis_workflow, _, _, project, _ = build_analysis_workflow(
        tmp_path,
        clarification_answers,
    )
    workspace = analysis_workflow.generate_plan(project.id)
    plan_content = AnalysisPlanContent.model_validate(
        workspace.plan.model_dump(include=set(AnalysisPlanContent.model_fields))
    )
    analysis_workflow.review_plan(
        project.id,
        AnalysisPlanReviewRequest(
            content=plan_content,
            status=AnalysisStatus.APPROVED,
            note="批准用于人因建议测试",
        ),
    )
    workspace = analysis_workflow.execute(project.id)
    analysis_workflow.review_result(
        project.id,
        AnalysisResultReviewRequest(
            status=AnalysisStatus.APPROVED,
            note="统计结果已复核",
        ),
    )
    database_path = tmp_path / "preparation.db"
    workflow = RecommendationWorkflow(
        RuleBasedRecommendationGenerator(),
        SQLiteRecommendationStore(database_path),
        SQLiteEvidenceStore(database_path),
        SQLiteExperimentStore(database_path),
        analysis_workflow,
    )
    return workflow, analysis_workflow, project, workspace.result


def test_report_is_traceable_editable_and_approvable(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    workflow, _, project, result = build_recommendation_workflow(
        tmp_path,
        clarification_answers,
    )
    report = workflow.generate(project.id)
    assert report.status is RecommendationStatus.PENDING_REVIEW
    assert report.source_analysis_result_id == result.id
    assert len(report.recommendations) == 3
    assert report.implementation_sequence == [
        recommendation.id for recommendation in report.recommendations
    ]
    assert all(
        recommendation.analysis_result_id == result.id
        for recommendation in report.recommendations
    )
    assert result.test_result.effect_size_name in report.conclusions[0].statistical_basis

    content = RecommendationReportContent.model_validate(
        report.model_dump(include=set(RecommendationReportContent.model_fields))
    )
    approved = workflow.review(
        project.id,
        RecommendationReportReviewRequest(
            content=content,
            status=RecommendationStatus.APPROVED,
            note="已核对证据、统计依据、适用边界和实施护栏",
        ),
    )
    assert approved.status is RecommendationStatus.APPROVED
    assert approved.generation.generator == "human"


def test_report_rejects_unapproved_evidence_reference(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    workflow, _, project, _ = build_recommendation_workflow(
        tmp_path,
        clarification_answers,
    )
    report = workflow.generate(project.id)
    content = RecommendationReportContent.model_validate(
        report.model_dump(include=set(RecommendationReportContent.model_fields))
    )
    invalid_conclusion = content.conclusions[0].model_copy(
        update={"evidence_item_ids": [uuid4()]}
    )
    invalid = content.model_copy(update={"conclusions": [invalid_conclusion]})
    with pytest.raises(ValueError, match="outside the approved matrix"):
        workflow.review(
            project.id,
            RecommendationReportReviewRequest(
                content=invalid,
                status=RecommendationStatus.NEEDS_REVISION,
                note="验证无效证据引用",
            ),
        )
    tampered_conclusion = content.conclusions[0].model_copy(
        update={"statistical_basis": "手工改写的统计依据不应被接受"}
    )
    tampered = content.model_copy(update={"conclusions": [tampered_conclusion]})
    with pytest.raises(ValueError, match="must match the approved result"):
        workflow.review(
            project.id,
            RecommendationReportReviewRequest(
                content=tampered,
                status=RecommendationStatus.APPROVED,
                note="验证统计依据不可篡改",
            ),
        )


def test_new_analysis_result_marks_report_stale(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    workflow, analysis_workflow, project, _ = build_recommendation_workflow(
        tmp_path,
        clarification_answers,
    )
    workflow.generate(project.id)
    analysis_workflow.execute(project.id)
    analysis_workflow.review_result(
        project.id,
        AnalysisResultReviewRequest(
            status=AnalysisStatus.APPROVED,
            note="批准重新执行的统计结果",
        ),
    )
    stale = workflow.get(project.id)
    assert stale.status is RecommendationStatus.STALE


def test_recommendation_http_flow(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    workflow, _, project, _ = build_recommendation_workflow(
        tmp_path,
        clarification_answers,
    )
    app = FastAPI()
    app.include_router(create_recommendation_router(workflow), prefix="/api")
    client = TestClient(app)
    generated = client.post(f"/api/projects/{project.id}/recommendations")
    assert generated.status_code == 200
    report = generated.json()
    content = {
        key: report[key]
        for key in RecommendationReportContent.model_fields
    }
    reviewed = client.put(
        f"/api/projects/{project.id}/recommendations",
        json={
            "content": content,
            "status": "approved",
            "note": "批准人因建议报告",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "approved"
