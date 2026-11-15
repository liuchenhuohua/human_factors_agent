from contextlib import AbstractContextManager
from typing import Protocol
from uuid import UUID


class ProjectWriteLock(Protocol):
    def hold(self, project_id: UUID) -> AbstractContextManager[None]: ...
