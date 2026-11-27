import asyncio
import json

import pytest

from app.domain.jobs import BackgroundJob
from app.job_events import BackgroundJobEventStream


class FakeTime:
    def __init__(self) -> None:
        self.value = 0.0

    def now(self) -> float:
        return self.value

    async def sleep(self, seconds: float) -> None:
        self.value += seconds


def event_data(event: str) -> list[dict]:
    line = next(line for line in event.splitlines() if line.startswith("data: "))
    return json.loads(line.removeprefix("data: "))


def test_job_event_stream_deduplicates_and_keeps_connection_alive() -> None:
    async def scenario() -> None:
        clock = FakeTime()
        jobs: list[BackgroundJob] = []

        async def load() -> list[BackgroundJob]:
            return [job.model_copy(deep=True) for job in jobs]

        async def connected() -> bool:
            return False

        stream = BackgroundJobEventStream(
            poll_seconds=1,
            keepalive_seconds=2,
            max_connection_seconds=10,
            clock=clock.now,
            sleep=clock.sleep,
        ).stream(load, connected)

        initial = await anext(stream)
        keepalive = await anext(stream)
        jobs.append(
            BackgroundJob(
                kind="test",
                owner_id="00000000-0000-0000-0000-000000000001",
            )
        )
        changed = await anext(stream)

        assert initial.startswith("event: jobs\n")
        assert event_data(initial) == []
        assert keepalive == ": keep-alive\n\n"
        assert event_data(changed)[0]["kind"] == "test"

    asyncio.run(scenario())


def test_job_event_stream_stops_after_disconnect() -> None:
    async def scenario() -> None:
        async def load() -> list[BackgroundJob]:
            raise AssertionError("disconnected streams must not load jobs")

        async def disconnected() -> bool:
            return True

        stream = BackgroundJobEventStream().stream(load, disconnected)

        with pytest.raises(StopAsyncIteration):
            await anext(stream)

    asyncio.run(scenario())
