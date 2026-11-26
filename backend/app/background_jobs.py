import logging
from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event, Lock, RLock, Thread
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from app.domain.job_ports import BackgroundJobLease, BackgroundJobStore
from app.domain.jobs import BackgroundJob, JobProgressEvent, JobResultValue
from app.domain.project import utc_now


JobOperation = Callable[["JobContext"], dict[str, JobResultValue]]
_RESULT_ADAPTER = TypeAdapter(dict[str, JobResultValue])
_LOGGER = logging.getLogger(__name__)


class JobNotFoundError(KeyError):
    pass


class JobManagerClosedError(RuntimeError):
    pass


class JobLeaseLostError(RuntimeError):
    pass


class JobContext:
    def __init__(
        self,
        manager: "BackgroundJobManager",
        lease: BackgroundJobLease,
    ) -> None:
        self._manager = manager
        self._lease = lease
        self.job_id = lease.job.id
        self.attempt = lease.token

    def update(self, progress: int, message: str) -> None:
        self._manager._update_running(self._lease, progress, message)


class BackgroundJobManager:
    """Coordinate leased background execution across one or more processes."""

    def __init__(
        self,
        *,
        max_workers: int = 2,
        executor: Executor | None = None,
        store: BackgroundJobStore | None = None,
        worker_id: str | None = None,
        lease_seconds: float = 30.0,
        poll_seconds: float = 1.0,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        if max_workers < 1:
            raise ValueError("Background job workers must be at least 1")
        if lease_seconds <= 0:
            raise ValueError("Background job lease must be positive")
        if poll_seconds <= 0 or poll_seconds * 2 >= lease_seconds:
            raise ValueError(
                "Background job polling must be positive and less than half the lease"
            )
        self._store = store or _InMemoryBackgroundJobStore()
        self._worker_id = worker_id or str(uuid4())
        self._lease_duration = timedelta(seconds=lease_seconds)
        self._poll_seconds = poll_seconds
        self._clock = clock
        self._max_workers = max_workers
        self._lock = RLock()
        self._dispatch_lock = Lock()
        self._wake = Event()
        self._stop = Event()
        self._accepting = True
        self._operations: dict[str, JobOperation] = {}
        self._active: dict[UUID, BackgroundJobLease] = {}
        self._executor = executor or ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="hfa-job",
        )
        self._coordinator = Thread(
            target=self._coordinate,
            name=f"hfa-job-coordinator-{self._worker_id[:8]}",
            daemon=True,
        )
        self._coordinator.start()

    def register(self, kind: str, operation: JobOperation) -> None:
        normalized_kind = self._normalize_kind(kind)
        with self._lock:
            if not self._accepting:
                raise JobManagerClosedError("Background job manager is closed")
            existing = self._operations.get(normalized_kind)
            if existing is not None and existing != operation:
                raise ValueError(
                    f"Background job kind already has an operation: {normalized_kind}"
                )
            self._operations[normalized_kind] = operation
        self._wake.set()
        self._dispatch_available()

    def submit(
        self,
        kind: str,
        owner_id: UUID,
        operation: JobOperation | None = None,
    ) -> BackgroundJob:
        normalized_kind = self._normalize_kind(kind)
        if operation is not None:
            self.register(normalized_kind, operation)
        with self._lock:
            if not self._accepting:
                raise JobManagerClosedError("Background job manager is closed")
            if normalized_kind not in self._operations:
                raise ValueError(
                    f"Background job kind has no registered operation: {normalized_kind}"
                )
            job = BackgroundJob(kind=normalized_kind, owner_id=owner_id)
            self._append_event(job, 0, "Queued")
            self._store.save(job)
        self._dispatch_available(preferred_id=job.id)
        self._wake.set()
        return job.model_copy(deep=True)

    def get(self, job_id: UUID) -> BackgroundJob:
        with self._lock:
            return self._require_job(job_id).model_copy(deep=True)

    def list(self, owner_id: UUID | None = None) -> list[BackgroundJob]:
        with self._lock:
            return [job.model_copy(deep=True) for job in self._store.list(owner_id)]

    def close(self) -> None:
        with self._lock:
            if not self._accepting:
                return
            self._accepting = False
        self._wake.set()
        self._executor.shutdown(wait=True, cancel_futures=False)
        self._stop.set()
        self._wake.set()
        self._coordinator.join(timeout=max(1.0, self._poll_seconds * 2))

    def _coordinate(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(self._poll_seconds)
            self._wake.clear()
            try:
                self._heartbeat_active()
                self._dispatch_available()
            except Exception:
                _LOGGER.exception("Background job coordination cycle failed")

    def _heartbeat_active(self) -> None:
        with self._lock:
            leases = list(self._active.values())
        now = self._clock()
        expires_at = now + self._lease_duration
        for lease in leases:
            self._store.heartbeat(
                lease,
                now=now,
                lease_expires_at=expires_at,
            )

    def _dispatch_available(self, preferred_id: UUID | None = None) -> None:
        if not self._dispatch_lock.acquire(blocking=False):
            return
        try:
            while True:
                with self._lock:
                    if not self._accepting or len(self._active) >= self._max_workers:
                        return
                    kinds = set(self._operations)
                now = self._clock()
                lease = self._store.claim(
                    self._worker_id,
                    kinds,
                    now=now,
                    lease_expires_at=now + self._lease_duration,
                    job_id=preferred_id,
                )
                if lease is None:
                    return
                with self._lock:
                    operation = self._operations.get(lease.job.kind)
                    if operation is None or not self._accepting:
                        return
                    self._active[lease.job.id] = lease
                try:
                    future = self._executor.submit(self._run, lease, operation)
                except Exception as error:
                    self._fail_claimed(lease, error)
                    self._release_active(lease.job.id)
                    raise
                future.add_done_callback(
                    lambda _future, job_id=lease.job.id: self._release_active(job_id)
                )
                preferred_id = None
        finally:
            self._dispatch_lock.release()

    def _run(self, lease: BackgroundJobLease, operation: JobOperation) -> None:
        job = lease.job.model_copy(deep=True)
        job.status = "running"
        job.attempt = lease.token
        job.started_at = job.started_at or self._clock()
        job.finished_at = None
        job.result = None
        job.error = None
        job.progress = 1
        job.message = "Retrying" if lease.resumed else "Started"
        self._append_event(job, 1, job.message)
        if not self._store.save_claimed(lease, job):
            return
        try:
            result = _RESULT_ADAPTER.validate_python(
                operation(JobContext(self, lease))
            )
        except JobLeaseLostError:
            return
        except Exception as error:
            self._fail_claimed(lease, error)
            return

        with self._lock:
            current = self._store.get(job.id)
            if current is None:
                return
            current.status = "succeeded"
            current.progress = 100
            current.message = "Completed"
            current.finished_at = self._clock()
            current.result = result
            self._append_event(current, 100, "Completed")
            self._store.save_claimed(lease, current)

    def _fail_claimed(self, lease: BackgroundJobLease, error: BaseException) -> None:
        with self._lock:
            job = self._store.get(lease.job.id)
            if job is None:
                return
            job.status = "failed"
            job.finished_at = self._clock()
            job.message = "Failed"
            job.error = str(error) or error.__class__.__name__
            self._append_event(job, job.progress, "Failed")
            self._store.save_claimed(lease, job)

    def _update_running(
        self,
        lease: BackgroundJobLease,
        progress: int,
        message: str,
    ) -> None:
        normalized_message = message.strip()
        if not normalized_message:
            raise ValueError("Background job progress message is required")
        if not 1 <= progress <= 99:
            raise ValueError("Running progress must be between 1 and 99")
        with self._lock:
            job = self._require_job(lease.job.id)
            if job.status != "running":
                raise JobLeaseLostError("Background job lease is no longer active")
            if progress < job.progress:
                raise ValueError("Background job progress cannot move backwards")
            job.progress = progress
            job.message = normalized_message
            self._append_event(job, progress, normalized_message)
            if not self._store.save_claimed(lease, job):
                raise JobLeaseLostError("Background job lease was replaced")

    def _release_active(self, job_id: UUID) -> None:
        with self._lock:
            self._active.pop(job_id, None)
        self._wake.set()

    def _require_job(self, job_id: UUID) -> BackgroundJob:
        job = self._store.get(job_id)
        if job is None:
            raise JobNotFoundError(f"Background job does not exist: {job_id}")
        return job

    @staticmethod
    def _normalize_kind(kind: str) -> str:
        normalized = kind.strip()
        if not normalized:
            raise ValueError("Background job kind is required")
        return normalized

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
        self._leases: dict[UUID, tuple[str, int, datetime]] = {}
        self._lock = Lock()

    def save(self, job: BackgroundJob) -> None:
        with self._lock:
            self._jobs[job.id] = job.model_copy(deep=True)

    def claim(
        self,
        worker_id: str,
        kinds: set[str],
        *,
        now: datetime,
        lease_expires_at: datetime,
        job_id: UUID | None = None,
    ) -> BackgroundJobLease | None:
        with self._lock:
            candidates = [
                job
                for job in self._jobs.values()
                if job.kind in kinds
                and (job_id is None or job.id == job_id)
                and (
                    job.status == "queued"
                    or (
                        job.status == "running"
                        and (
                            job.id not in self._leases
                            or self._leases[job.id][2] <= now
                        )
                    )
                )
            ]
            if not candidates:
                return None
            job = min(candidates, key=lambda current: current.created_at)
            previous = self._leases.get(job.id)
            token = (previous[1] if previous else job.attempt) + 1
            self._leases[job.id] = (worker_id, token, lease_expires_at)
            return BackgroundJobLease(
                job=job.model_copy(deep=True),
                worker_id=worker_id,
                token=token,
                resumed=job.status == "running",
            )

    def save_claimed(
        self,
        lease: BackgroundJobLease,
        job: BackgroundJob,
    ) -> bool:
        with self._lock:
            active = self._leases.get(job.id)
            if active is None or active[:2] != (lease.worker_id, lease.token):
                return False
            self._jobs[job.id] = job.model_copy(deep=True)
            if job.status in {"succeeded", "failed"}:
                self._leases.pop(job.id, None)
            return True

    def heartbeat(
        self,
        lease: BackgroundJobLease,
        *,
        now: datetime,
        lease_expires_at: datetime,
    ) -> bool:
        del now
        with self._lock:
            active = self._leases.get(lease.job.id)
            if active is None or active[:2] != (lease.worker_id, lease.token):
                return False
            self._leases[lease.job.id] = (
                lease.worker_id,
                lease.token,
                lease_expires_at,
            )
            return True

    def get(self, job_id: UUID) -> BackgroundJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy(deep=True) if job is not None else None

    def list(self, owner_id: UUID | None = None) -> list[BackgroundJob]:
        with self._lock:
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
