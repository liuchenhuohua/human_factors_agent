from typing import Protocol
from uuid import UUID

from app.domain.jobs import BackgroundJob


class BackgroundJobStore(Protocol):
    def save(self, job: BackgroundJob) -> None: ...

    def get(self, job_id: UUID) -> BackgroundJob | None: ...

    def list(self, owner_id: UUID | None = None) -> list[BackgroundJob]: ...
