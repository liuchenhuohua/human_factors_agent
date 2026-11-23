from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from threading import RLock
from uuid import UUID

from pydantic import TypeAdapter

from app.domain.job_ports import BackgroundJobStore
from app.domain.jobs import BackgroundJob, JobProgressEvent, JobResultValue
from app.domain.project import utc_now


JobOperation = Callable[["JobContext"], dict[str, JobResultValue]]
_RESULT_ADAPTER = TypeAdapter(dict[str, JobResultValue])


class JobNotFoundError(KeyError):
    pass


class JobManagerClosedError(RuntimeError):
    pass


class JobContext:
    def __init__(self, manager: "BackgroundJobManager", job_id: UUID) -> None:
        self._manager = manager
        self.job_id = job_id

    def update(self, progress: int, message: str) -> None:
        self._manager._update_running(self.job_id, progress, message)


class BackgroundJobManager:
    """Owns bounded background execution and observable job state."""

    def __init__(
        self,
        *,
        max_workers: int = 2,
        executor: Executor | None = None,
        store: BackgroundJobStore | None = None,
    ) -> None:
        if max_workers < 1:
            raise ValueError("Background job workers must be at least 1")
        self._store = store or _InMemoryBackgroundJobStore()
        self._lock = RLock()
        self._accepting = True
        self._recover_incomplete_jobs()
        self._executor = executor or ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="hfa-job",
        )

    def submit(
        self,
        kind: str,
        owner_id: UUID,
        operation: JobOperation,
    ) -> BackgroundJob:
        normalized_kind = kind.strip()
        if not normalized_kind:
            raise ValueError("Background job kind is required")
        with self._lock:
            if not self._accepting:
                raise JobManagerClosedError("Background job manager is closed")
            job = BackgroundJob(kind=normalized_kind, owner_id=owner_id)
            self._append_event(job, 0, "Queued")
            self._store.save(job)
            try:
                self._executor.submit(self._run, job.id, operation)
            except Exception as error:
                job.status = "failed"
                job.finished_at = utc_now()
                job.message = "Failed"
                job.error = str(error) or error.__class__.__name__
                self._append_event(job, job.progress, "Failed")
                self._store.save(job)
                raise
            return job.model_copy(deep=True)

    def get(self, job_id: UUID) -> BackgroundJob:
        with self._lock:
            job = self._require_job(job_id)
            return job.model_copy(deep=True)

    def list(self, owner_id: UUID | None = None) -> list[BackgroundJob]:
        with self._lock:
            return [job.model_copy(deep=True) for job in self._store.list(owner_id)]

    def close(self) -> None:
        with self._lock:
            if not self._accepting:
                return
            self._accepting = False
        self._executor.shutdown(wait=True, cancel_futures=False)

    def _run(self, job_id: UUID, operation: JobOperation) -> None:
        with self._lock:
            job = self._require_job(job_id)
            job.status = "running"
            job.started_at = utc_now()
            job.progress = 1
            job.message = "Started"
            self._append_event(job, 1, "Started")
            self._store.save(job)
        try:
            result = _RESULT_ADAPTER.validate_python(
                operation(JobContext(self, job_id))
            )
        except Exception as error:
            with self._lock:
                job = self._require_job(job_id)
                job.status = "failed"
                job.finished_at = utc_now()
                job.message = "Failed"
                job.error = str(error) or error.__class__.__name__
                self._append_event(job, job.progress, "Failed")
                self._store.save(job)
            return
        with self._lock:
            job = self._require_job(job_id)
            job.status = "succeeded"
            job.progress = 100
            job.message = "Completed"
            job.finished_at = utc_now()
            job.result = result
            self._append_event(job, 100, "Completed")
            self._store.save(job)

    def _update_running(self, job_id: UUID, progress: int, message: str) -> None:
        normalized_message = message.strip()
        if not normalized_message:
            raise ValueError("Background job progress message is required")
        if not 1 <= progress <= 99:
            raise ValueError("Running progress must be between 1 and 99")
        with self._lock:
            job = self._require_job(job_id)
            if job.status != "running":
                raise RuntimeError("Only running jobs can report progress")
            if progress < job.progress:
                raise ValueError("Background job progress cannot move backwards")
            job.progress = progress
            job.message = normalized_message
            self._append_event(job, progress, normalized_message)
            self._store.save(job)

    def _recover_incomplete_jobs(self) -> None:
        for job in self._store.list():
            if job.status not in {"queued", "running"}:
                continue
            job.status = "failed"
            job.finished_at = utc_now()
            job.message = "Interrupted"
            job.error = "Application restarted before the background job completed"
            self._append_event(job, job.progress, "Interrupted")
            self._store.save(job)

    def _require_job(self, job_id: UUID) -> BackgroundJob:
        job = self._store.get(job_id)
        if job is None:
            raise JobNotFoundError(f"Background job does not exist: {job_id}")
        return job

    @staticmethod
    def _append_event(job: BackgroundJob, progress: int, message: str) -> None:
        job.events.append(
            JobProgressEvent(
                sequence=len(job.events) + 1,
                progress=progress,
                message=message,
            )
        )


class _InMemoryBackgroundJobStore:
    def __init__(self) -> None:
        self._jobs: dict[UUID, BackgroundJob] = {}

    def save(self, job: BackgroundJob) -> None:
        self._jobs[job.id] = job.model_copy(deep=True)

    def get(self, job_id: UUID) -> BackgroundJob | None:
        job = self._jobs.get(job_id)
        return job.model_copy(deep=True) if job is not None else None

    def list(self, owner_id: UUID | None = None) -> list[BackgroundJob]:
        jobs = (
            self._jobs.values()
            if owner_id is None
            else (job for job in self._jobs.values() if job.owner_id == owner_id)
        )
        return [
            job.model_copy(deep=True)
            for job in sorted(
                jobs,
                key=lambda current: current.created_at,
                reverse=True,
            )
        ]
