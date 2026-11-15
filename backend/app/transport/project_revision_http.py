import re
from collections.abc import Iterator
from uuid import UUID

import anyio
from fastapi import HTTPException, Request, status
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.adapters.project_write_lock import InProcessProjectWriteLock
from app.domain.concurrency import ProjectWriteLock
from app.workflows.project_revision_workflow import (
    ProjectRevisionWorkflow,
    RevisionConflictError,
)


_PROJECT_PATH = re.compile(
    r"/projects/(?P<project_id>[0-9a-fA-F]{8}-[0-9a-fA-F-]{27,36})(?:/|$)"
)
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class ProjectRevisionHttp:
    def __init__(
        self,
        workflow: ProjectRevisionWorkflow,
        write_lock: ProjectWriteLock | None = None,
    ) -> None:
        self.workflow = workflow
        self._write_lock = write_lock or InProcessProjectWriteLock()

    def require_current_revision(self, request: Request) -> Iterator[None]:
        if request.method in _SAFE_METHODS:
            yield
            return
        project_id_text = request.path_params.get("project_id")
        if project_id_text is None:
            yield
            return
        project_id = UUID(project_id_text)
        with self._write_lock.hold(project_id):
            presented = request.headers.get("if-match")
            if presented is None:
                current = self.workflow.current_etag(project_id)
                raise HTTPException(
                    status_code=status.HTTP_428_PRECONDITION_REQUIRED,
                    detail="缺少项目修订号，请重新打开项目后再保存",
                    headers={"ETag": current},
                )
            try:
                self.workflow.require_match(project_id, presented)
            except KeyError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except RevisionConflictError as error:
                raise HTTPException(
                    status_code=status.HTTP_412_PRECONDITION_FAILED,
                    detail=str(error),
                    headers={"ETag": error.current_etag},
                ) from error
            yield

class ProjectEtagMiddleware:
    """Attach the post-request project revision without buffering response bodies."""

    def __init__(self, app: ASGIApp, workflow: ProjectRevisionWorkflow) -> None:
        self.app = app
        self.workflow = workflow

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        match = _PROJECT_PATH.search(scope.get("path", ""))

        async def send_with_etag(message: Message) -> None:
            if (
                match is not None
                and message["type"] == "http.response.start"
                and 200 <= message["status"] < 400
            ):
                try:
                    project_id = UUID(match.group("project_id"))
                    etag = await anyio.to_thread.run_sync(
                        self.workflow.current_etag,
                        project_id,
                    )
                    MutableHeaders(scope=message).append("ETag", etag)
                except (KeyError, ValueError):
                    pass
            await send(message)

        await self.app(scope, receive, send_with_etag)

