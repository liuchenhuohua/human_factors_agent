import logging
from typing import Protocol

from app.domain.workspace import ProjectWorkspaceSnapshot

logger = logging.getLogger(__name__)


class ObjectDeleter(Protocol):
    def delete(self, key: str) -> None: ...


class ThreadDeleter(Protocol):
    def delete_thread(self, thread_id: str) -> None: ...


class ProjectResourceCleaner:
    """Best-effort removal of files and workflow checkpoints owned by a project.

    Database rows are removed first by the purger; anything that fails here is
    logged and returned instead of resurrecting a half-deleted project.
    """

    def __init__(
        self,
        documents: ObjectDeleter,
        datasets: ObjectDeleter,
        checkpointer: ThreadDeleter,
    ) -> None:
        self._documents = documents
        self._datasets = datasets
        self._checkpointer = checkpointer

    def clean(self, snapshot: ProjectWorkspaceSnapshot) -> list[str]:
        project_id = snapshot.project.id
        failures: list[str] = []

        def attempt(description: str, action) -> None:
            try:
                action()
            except Exception as error:  # noqa: BLE001 - cleanup must not abort deletion
                logger.warning("Project %s cleanup failed for %s: %s", project_id, description, error)
                failures.append(description)

        if snapshot.evidence is not None:
            for document in snapshot.evidence.documents:
                attempt(
                    f"document {document.storage_key}",
                    lambda key=document.storage_key: self._documents.delete(key),
                )
        if snapshot.datasets is not None:
            for dataset in snapshot.datasets.datasets:
                attempt(
                    f"dataset {dataset.storage_key}",
                    lambda key=dataset.storage_key: self._datasets.delete(key),
                )
        for thread_id in (str(project_id), f"evidence:{project_id}"):
            attempt(
                f"checkpoint {thread_id}",
                lambda thread=thread_id: self._checkpointer.delete_thread(thread),
            )
        return failures
