from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

from app.background_jobs import JobNotFoundError
from app.domain.identity import UserAccount
from app.domain.jobs import BackgroundJob
from app.job_events import BackgroundJobEventStream
from app.transport.identity_http import IdentityHttp
from app.workflows.migration_job_workflow import (
    JobResultNotReadyError,
    JobResultUnavailableError,
    MigrationJobUnavailableError,
    MigrationJobWorkflow,
)


def create_job_router(
    workflow: MigrationJobWorkflow,
    identity_http: IdentityHttp,
) -> APIRouter:
    router = APIRouter(prefix="/jobs", tags=["background-jobs"])
    event_stream = BackgroundJobEventStream()

    @router.post(
        "/migration-bundles",
        response_model=BackgroundJob,
        status_code=status.HTTP_202_ACCEPTED,
    )
    def create_migration_bundle(
        user: Annotated[UserAccount, Depends(identity_http.current_user)],
    ) -> BackgroundJob:
        try:
            return workflow.start(user)
        except PermissionError as error:
            raise HTTPException(status_code=403, detail=str(error)) from error
        except MigrationJobUnavailableError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @router.get("", response_model=list[BackgroundJob])
    def list_jobs(
        user: Annotated[UserAccount, Depends(identity_http.current_user)],
    ) -> list[BackgroundJob]:
        return workflow.list(user)

    @router.get("/events")
    async def stream_jobs(
        request: Request,
        user: Annotated[UserAccount, Depends(identity_http.current_user)],
    ) -> StreamingResponse:
        async def load_jobs() -> list[BackgroundJob]:
            return await run_in_threadpool(workflow.list, user)

        return StreamingResponse(
            event_stream.stream(load_jobs, request.is_disconnected),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @router.get("/{job_id}", response_model=BackgroundJob)
    def get_job(
        job_id: UUID,
        user: Annotated[UserAccount, Depends(identity_http.current_user)],
    ) -> BackgroundJob:
        try:
            return workflow.get(job_id, user)
        except JobNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @router.get("/{job_id}/result")
    def download_result(
        job_id: UUID,
        user: Annotated[UserAccount, Depends(identity_http.current_user)],
    ) -> FileResponse:
        try:
            output_path = workflow.result_path(job_id, user)
        except JobNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except JobResultNotReadyError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except JobResultUnavailableError as error:
            raise HTTPException(status_code=410, detail=str(error)) from error
        return FileResponse(
            output_path,
            media_type="application/zip",
            filename=output_path.name,
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    return router
