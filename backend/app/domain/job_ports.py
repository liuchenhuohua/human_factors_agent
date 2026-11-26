from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain.jobs import BackgroundJob


@dataclass(frozen=True)
class BackgroundJobLease:
    job: BackgroundJob
    worker_id: str
    token: int
    resumed: bool


class BackgroundJobStore(Protocol):
    def save(self, job: BackgroundJob) -> None: ...

    def claim(
        self,
        worker_id: str,
        kinds: set[str],
        *,
        now: datetime,
        lease_expires_at: datetime,
        job_id: UUID | None = None,
    ) -> BackgroundJobLease | None: ...

    def save_claimed(
        self,
        lease: BackgroundJobLease,
        job: BackgroundJob,
    ) -> bool: ...

    def heartbeat(
        self,
        lease: BackgroundJobLease,
        *,
        now: datetime,
        lease_expires_at: datetime,
    ) -> bool: ...

    def get(self, job_id: UUID) -> BackgroundJob | None: ...

    def list(self, owner_id: UUID | None = None) -> list[BackgroundJob]: ...
