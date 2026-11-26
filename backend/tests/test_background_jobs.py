from concurrent.futures import Executor, Future
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from app.adapters.background_job_stores import SQLiteBackgroundJobStore
from app.adapters.sqlite_identity_store import SQLiteIdentityStore
from app.background_jobs import BackgroundJobManager, JobManagerClosedError
from app.domain.jobs import BackgroundJob, JobProgressEvent
from app.domain.project import utc_now


class InlineExecutor(Executor):
    def __init__(self) -> None:
        self.closed = False

    def submit(self, fn, /, *args, **kwargs):
        future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as error:
            future.set_exception(error)
        return future

    def shutdown(self, wait=True, *, cancel_futures=False) -> None:
        self.closed = True


def test_background_job_records_monotonic_progress_and_result() -> None:
    executor = InlineExecutor()
    manager = BackgroundJobManager(executor=executor)

    def operation(context):
        context.update(25, "Collected inputs")
        context.update(80, "Produced output")
        return {"items": 3, "filename": "result.zip"}

    submitted = manager.submit("test", uuid4(), operation)
    completed = manager.get(submitted.id)

    assert completed.status == "succeeded"
    assert completed.progress == 100
    assert completed.result == {"items": 3, "filename": "result.zip"}
    assert [event.progress for event in completed.events] == [0, 1, 25, 80, 100]
    assert [event.sequence for event in completed.events] == [1, 2, 3, 4, 5]
    assert [job.id for job in manager.list(completed.owner_id)] == [completed.id]
    assert manager.list(uuid4()) == []
    submitted.message = "caller mutation"
    assert manager.get(submitted.id).message == "Completed"

    manager.close()
    assert executor.closed is True


def test_background_job_captures_failure_and_rejects_backward_progress() -> None:
    manager = BackgroundJobManager(executor=InlineExecutor())

    def operation(context):
        context.update(60, "First stage")
        context.update(40, "Invalid stage")
        return {}

    job = manager.submit("test", uuid4(), operation)
    failed = manager.get(job.id)

    assert failed.status == "failed"
    assert failed.progress == 60
    assert failed.message == "Failed"
    assert failed.error == "Background job progress cannot move backwards"
    assert [event.progress for event in failed.events] == [0, 1, 60, 60]
    manager.close()


def test_closed_background_job_manager_rejects_new_work() -> None:
    manager = BackgroundJobManager(executor=InlineExecutor())
    manager.close()

    with pytest.raises(JobManagerClosedError, match="closed"):
        manager.submit("test", uuid4(), lambda _context: {})


def create_persistent_store(database_path: Path):
    identity = SQLiteIdentityStore(database_path)
    owner = identity.create_account("jobs@example.com", "digest")
    return SQLiteBackgroundJobStore(database_path), owner


def test_background_jobs_survive_manager_restart(tmp_path: Path) -> None:
    database_path = tmp_path / "jobs.db"
    store, owner = create_persistent_store(database_path)
    first = BackgroundJobManager(executor=InlineExecutor(), store=store)
    completed = first.submit(
        "persistent-test",
        owner.id,
        lambda context: (
            context.update(70, "Persisted progress")
            or {"filename": "persisted.zip"}
        ),
    )
    first.close()

    restarted = BackgroundJobManager(
        executor=InlineExecutor(),
        store=SQLiteBackgroundJobStore(database_path),
    )

    restored = restarted.get(completed.id)
    assert restored.status == "succeeded"
    assert restored.result == {"filename": "persisted.zip"}
    assert [event.progress for event in restored.events] == [0, 1, 70, 100]
    restarted.close()


def test_expired_job_is_retried_by_registered_operation(tmp_path: Path) -> None:
    database_path = tmp_path / "interrupted.db"
    store, owner = create_persistent_store(database_path)
    incomplete = BackgroundJob(
        kind="persistent-test",
        owner_id=owner.id,
        status="running",
        progress=45,
        message="Working",
        started_at=utc_now(),
        events=[
            JobProgressEvent(
                sequence=1,
                progress=45,
                message="Working",
            )
        ],
    )
    store.save(incomplete)

    manager = BackgroundJobManager(
        executor=InlineExecutor(),
        store=store,
        worker_id="replacement-worker",
    )
    manager.register(
        "persistent-test",
        lambda context: (
            context.update(70, "Replacement progress") or {"recovered": True}
        ),
    )

    recovered = manager.get(incomplete.id)
    assert recovered.status == "succeeded"
    assert recovered.progress == 100
    assert recovered.attempt == 1
    assert recovered.message == "Completed"
    assert recovered.finished_at is not None
    assert recovered.error is None
    assert recovered.result == {"recovered": True}
    assert [event.message for event in recovered.events[-3:]] == [
        "Retrying",
        "Replacement progress",
        "Completed",
    ]
    manager.close()


def test_sqlite_lease_heartbeat_takeover_and_fencing(tmp_path: Path) -> None:
    database_path = tmp_path / "leases.db"
    first_store, owner = create_persistent_store(database_path)
    second_store = SQLiteBackgroundJobStore(database_path)
    queued = BackgroundJob(kind="leased-test", owner_id=owner.id)
    first_store.save(queued)
    now = utc_now()

    first = first_store.claim(
        "worker-1",
        {"leased-test"},
        now=now,
        lease_expires_at=now + timedelta(seconds=30),
    )

    assert first is not None
    assert first.token == 1
    assert second_store.claim(
        "worker-2",
        {"leased-test"},
        now=now + timedelta(seconds=10),
        lease_expires_at=now + timedelta(seconds=40),
    ) is None
    assert first_store.heartbeat(
        first,
        now=now + timedelta(seconds=20),
        lease_expires_at=now + timedelta(seconds=50),
    )
    assert second_store.claim(
        "worker-2",
        {"leased-test"},
        now=now + timedelta(seconds=40),
        lease_expires_at=now + timedelta(seconds=70),
    ) is None

    replacement = second_store.claim(
        "worker-2",
        {"leased-test"},
        now=now + timedelta(seconds=51),
        lease_expires_at=now + timedelta(seconds=81),
    )

    assert replacement is not None
    assert replacement.token == 2
    assert replacement.resumed is True
    stale_job = first.job.model_copy(update={"status": "failed"})
    assert first_store.save_claimed(first, stale_job) is False
    completed = replacement.job.model_copy(
        update={"status": "succeeded", "attempt": replacement.token}
    )
    assert second_store.save_claimed(replacement, completed) is True
    assert second_store.get(queued.id).status == "succeeded"
