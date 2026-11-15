import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.engine import Engine


class InProcessProjectWriteLock:
    def __init__(self) -> None:
        self._locks: dict[UUID, Lock] = {}
        self._guard = Lock()

    @contextmanager
    def hold(self, project_id: UUID) -> Iterator[None]:
        lock = self._lock_for(project_id)
        with lock:
            yield

    def _lock_for(self, project_id: UUID) -> Lock:
        with self._guard:
            return self._locks.setdefault(project_id, Lock())


class PostgresProjectWriteLock:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def hold(self, project_id: UUID) -> Iterator[None]:
        lock_key = project_advisory_lock_key(project_id)
        with self._engine.connect() as connection:
            with connection.begin():
                connection.execute(
                    sa.text("SELECT pg_advisory_xact_lock(:lock_key)"),
                    {"lock_key": lock_key},
                )
                yield


def project_advisory_lock_key(project_id: UUID) -> int:
    digest = hashlib.sha256(project_id.bytes).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=True)
