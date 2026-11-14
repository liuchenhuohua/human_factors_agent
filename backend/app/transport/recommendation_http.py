from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.domain.recommendation import (
    RecommendationReport,
    RecommendationReportReviewRequest,
)
from app.domain.recommendation_ports import RecommendationGenerationError
from app.workflows.recommendation_workflow import RecommendationWorkflow


def create_recommendation_router(workflow: RecommendationWorkflow) -> APIRouter:
    router = APIRouter()

    @router.get(
        "/projects/{project_id}/recommendations",
        response_model=RecommendationReport,
    )
    def get_report(project_id: UUID) -> RecommendationReport:
        report = workflow.get(project_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Recommendation report not found")
        return report

    @router.post(
        "/projects/{project_id}/recommendations",
        response_model=RecommendationReport,
    )
    def generate_report(project_id: UUID) -> RecommendationReport:
        try:
            return workflow.generate(project_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except RecommendationGenerationError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error

    @router.put(
        "/projects/{project_id}/recommendations",
        response_model=RecommendationReport,
    )
    def review_report(
        project_id: UUID,
        request: RecommendationReportReviewRequest,
    ) -> RecommendationReport:
        try:
            return workflow.review(project_id, request)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    return router
