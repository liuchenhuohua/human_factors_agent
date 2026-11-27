import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable

from pydantic import TypeAdapter

from app.domain.jobs import BackgroundJob


JobSnapshotLoader = Callable[[], Awaitable[list[BackgroundJob]]]
DisconnectCheck = Callable[[], Awaitable[bool]]
Sleep = Callable[[float], Awaitable[None]]
_JOBS_ADAPTER = TypeAdapter(list[BackgroundJob])


class BackgroundJobEventStream:
    """Emit deduplicated job snapshots as a bounded SSE connection."""

    def __init__(
        self,
        *,
        poll_seconds: float = 1.0,
        keepalive_seconds: float = 15.0,
        max_connection_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        if poll_seconds <= 0:
            raise ValueError("SSE polling interval must be positive")
        if keepalive_seconds < poll_seconds:
            raise ValueError("SSE keepalive must not be shorter than polling")
        if max_connection_seconds <= keepalive_seconds:
            raise ValueError("SSE connection lifetime must exceed keepalive")
        self._poll_seconds = poll_seconds
        self._keepalive_seconds = keepalive_seconds
        self._max_connection_seconds = max_connection_seconds
        self._clock = clock
        self._sleep = sleep

    async def stream(
        self,
        load: JobSnapshotLoader,
        disconnected: DisconnectCheck,
    ) -> AsyncIterator[str]:
        started_at = self._clock()
        last_write_at = started_at
        last_payload: bytes | None = None
        while self._clock() - started_at < self._max_connection_seconds:
            if await disconnected():
                return
            jobs = await load()
            payload = _JOBS_ADAPTER.dump_json(jobs)
            now = self._clock()
            if payload != last_payload:
                yield _jobs_event(payload)
                last_payload = payload
                last_write_at = now
            elif now - last_write_at >= self._keepalive_seconds:
                yield ": keep-alive\n\n"
                last_write_at = now
            remaining = self._max_connection_seconds - (self._clock() - started_at)
            if remaining <= 0:
                return
            await self._sleep(min(self._poll_seconds, remaining))


def _jobs_event(payload: bytes) -> str:
    return (
        "event: jobs\n"
        "retry: 1500\n"
        f"data: {payload.decode('utf-8')}\n\n"
    )
