from concurrent.futures import Executor, Future
from uuid import uuid4

import pytest

from app.background_jobs import BackgroundJobManager, JobManagerClosedError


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
