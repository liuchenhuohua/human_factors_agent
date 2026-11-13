from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.adapters.scipy_analysis_engine import AnalysisExecutionError
from app.domain.analysis import (
    AnalysisPlanReviewRequest,
    AnalysisResultReviewRequest,
    AnalysisWorkspace,
)
from app.workflows.analysis_workflow import AnalysisWorkflow


def create_analysis_router(workflow: AnalysisWorkflow) -> APIRouter:
    router = APIRouter()

    @router.get("/projects/{project_id}/analysis", response_model=AnalysisWorkspace)
    def get_analysis(project_id: UUID) -> AnalysisWorkspace:
        workspace = workflow.get(project_id)
        if workspace is None:
            raise HTTPException(status_code=404, detail="Analysis workspace not found")
        return workspace

    @router.post(
        "/projects/{project_id}/analysis/plan",
        response_model=AnalysisWorkspace,
    )
    def generate_plan(project_id: UUID) -> AnalysisWorkspace:
        try:
            return workflow.generate_plan(project_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @router.put(
        "/projects/{project_id}/analysis/plan",
        response_model=AnalysisWorkspace,
    )
    def review_plan(
        project_id: UUID,
        request: AnalysisPlanReviewRequest,
    ) -> AnalysisWorkspace:
        try:
            return workflow.review_plan(project_id, request)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @router.post(
        "/projects/{project_id}/analysis/run",
        response_model=AnalysisWorkspace,
    )
    def execute(project_id: UUID) -> AnalysisWorkspace:
        try:
            return workflow.execute(project_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except AnalysisExecutionError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @router.put(
        "/projects/{project_id}/analysis/result",
        response_model=AnalysisWorkspace,
    )
    def review_result(
        project_id: UUID,
        request: AnalysisResultReviewRequest,
    ) -> AnalysisWorkspace:
        try:
            return workflow.review_result(project_id, request)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    return router
