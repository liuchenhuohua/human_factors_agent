from uuid import UUID

from fastapi import APIRouter, HTTPException, Response

from app.adapters.decision_package_exporter import (
    DecisionPackageError,
    DecisionPackageExporter,
)
from app.domain.workspace import ProjectSummary, ProjectWorkspaceSnapshot
from app.workflows.workspace_workflow import ProjectWorkspaceWorkflow


def create_workspace_router(
    workflow: ProjectWorkspaceWorkflow,
    exporter: DecisionPackageExporter,
) -> APIRouter:
    router = APIRouter()

    @router.get("/workspaces", response_model=list[ProjectSummary])
    def list_workspaces() -> list[ProjectSummary]:
        return workflow.list()

    @router.get(
        "/projects/{project_id}/workspace",
        response_model=ProjectWorkspaceSnapshot,
    )
    def get_workspace(project_id: UUID) -> ProjectWorkspaceSnapshot:
        return _get_workspace(workflow, project_id)

    @router.get("/projects/{project_id}/decision-package.docx")
    def export_docx(project_id: UUID) -> Response:
        snapshot = _get_workspace(workflow, project_id)
        return _export_response(
            lambda: exporter.build_docx(snapshot),
            exporter.docx_content_type,
            f"human-factors-{project_id}-decision-package.docx",
        )

    @router.get("/projects/{project_id}/decision-package.pdf")
    def export_pdf(project_id: UUID) -> Response:
        snapshot = _get_workspace(workflow, project_id)
        return _export_response(
            lambda: exporter.build_pdf(snapshot),
            "application/pdf",
            f"human-factors-{project_id}-decision-package.pdf",
        )

    @router.get("/projects/{project_id}/decision-package.json")
    def export_json(project_id: UUID) -> Response:
        snapshot = _get_workspace(workflow, project_id)
        return _export_response(
            lambda: exporter.build_json(snapshot),
            "application/json; charset=utf-8",
            f"human-factors-{project_id}-decision-package.json",
        )

    return router


def _get_workspace(
    workflow: ProjectWorkspaceWorkflow,
    project_id: UUID,
) -> ProjectWorkspaceSnapshot:
    try:
        return workflow.get(project_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


def _export_response(builder, content_type: str, filename: str) -> Response:
    try:
        content = builder()
    except DecisionPackageError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return Response(
        content=content,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
