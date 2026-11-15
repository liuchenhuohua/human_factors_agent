import hashlib
import hmac
from uuid import UUID

from app.workflows.workspace_workflow import ProjectWorkspaceWorkflow


class RevisionConflictError(ValueError):
    def __init__(self, current_etag: str) -> None:
        super().__init__("项目已在另一个窗口更新，请重新打开项目后再保存")
        self.current_etag = current_etag


class ProjectRevisionWorkflow:
    """Compute and enforce one opaque revision for the complete project workspace."""

    def __init__(self, workspace: ProjectWorkspaceWorkflow) -> None:
        self._workspace = workspace

    def current_etag(self, project_id: UUID) -> str:
        snapshot = self._workspace.get(project_id)
        canonical = snapshot.model_dump_json(exclude={"retrieved_at"})
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return f'"hfa-{digest}"'

    def require_match(self, project_id: UUID, presented_etag: str) -> str:
        current_etag = self.current_etag(project_id)
        if not hmac.compare_digest(presented_etag.strip(), current_etag):
            raise RevisionConflictError(current_etag)
        return current_etag

