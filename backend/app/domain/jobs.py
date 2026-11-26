from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from app.domain.project import utc_now


JobStatus = Literal["queued", "running", "succeeded", "failed"]
JobResultValue = str | int | float | bool | None


class JobProgressEvent(BaseModel):
    sequence: int = Field(ge=1)
    progress: int = Field(ge=0, le=100)
    message: str = Field(min_length=1, max_length=500)
    created_at: datetime = Field(default_factory=utc_now)


class BackgroundJob(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    kind: str = Field(min_length=1, max_length=100)
    owner_id: UUID
    status: JobStatus = "queued"
    attempt: int = Field(default=0, ge=0)
    progress: int = Field(default=0, ge=0, le=100)
    message: str = "Queued"
    created_at: datetime = Field(default_factory=utc_now)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    result: dict[str, JobResultValue] | None = None
    error: str | None = None
    events: list[JobProgressEvent] = Field(default_factory=list)
