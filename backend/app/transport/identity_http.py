from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.domain.identity import AuthCredentials, AuthSession, UserAccount
from app.workflows.identity_workflow import AuthenticationError, IdentityWorkflow
from app.workflows.project_workflow import ProjectWorkflow


class IdentityHttp:
    def __init__(self, workflow: IdentityWorkflow) -> None:
        self.workflow = workflow
        self.bearer = HTTPBearer(auto_error=False)

    def current_user(
        self,
        request: Request,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None,
            Depends(HTTPBearer(auto_error=False)),
        ] = None,
    ) -> UserAccount:
        cached = getattr(request.state, "current_user", None)
        if cached is not None:
            return cached
        if credentials is None or credentials.scheme.lower() != "bearer":
            self._unauthorized()
        try:
            user = self.workflow.authenticate(credentials.credentials)
        except AuthenticationError as error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(error),
                headers={"WWW-Authenticate": "Bearer"},
            ) from error
        request.state.current_user = user
        request.state.access_token = credentials.credentials
        return user

    def require_project_access(
        self,
        request: Request,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None,
            Depends(HTTPBearer(auto_error=False)),
        ] = None,
    ) -> UserAccount | None:
        if request.url.path.endswith("/health"):
            return None
        user = self.current_user(request, credentials)
        project_id = request.path_params.get("project_id")
        if project_id is None:
            return user
        try:
            self.workflow.require_project_access(user, UUID(project_id))
        except PermissionError as error:
            raise HTTPException(status_code=403, detail=str(error)) from error
        return user

    @staticmethod
    def _unauthorized() -> None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )


def create_identity_router(
    identity: IdentityWorkflow,
    identity_http: IdentityHttp,
    projects: ProjectWorkflow,
) -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["identity"])

    @router.post(
        "/register",
        response_model=AuthSession,
        status_code=status.HTTP_201_CREATED,
    )
    def register(credentials: AuthCredentials) -> AuthSession:
        try:
            session = identity.register(credentials)
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        identity.claim_unowned_projects(
            session.user,
            [project.id for project in projects.list()],
        )
        return session

    @router.post("/login", response_model=AuthSession)
    def login(credentials: AuthCredentials) -> AuthSession:
        try:
            return identity.login(credentials)
        except AuthenticationError as error:
            raise HTTPException(status_code=401, detail=str(error)) from error

    @router.get("/session", response_model=UserAccount)
    def session(
        user: Annotated[UserAccount, Depends(identity_http.current_user)],
    ) -> UserAccount:
        return user

    @router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
    def logout(
        request: Request,
        _: Annotated[UserAccount, Depends(identity_http.current_user)],
    ) -> None:
        identity.logout(request.state.access_token)

    return router

