import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Lock
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine

from app.database_migrations import ensure_sqlite_database_schema
from app.database_schema import background_jobs
from app.domain.jobs import BackgroundJob
from app.domain.project import utc_now


class SQLiteBackgroundJobStore:
    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path
        self._lock = Lock()
        ensure_sqlite_database_schema(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database_path, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        return connection

    def save(self, job: BackgroundJob) -> None:
        values = _job_values(job)
        with self._lock, closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO background_jobs
                        (id, owner_id, status, created_at, updated_at, payload)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        owner_id = excluded.owner_id,
                        status = excluded.status,
                        created_at = excluded.created_at,
                        updated_at = excluded.updated_at,
                        payload = excluded.payload
                    """,
                    tuple(values[column] for column in _JOB_COLUMNS),
                )

    def get(self, job_id: UUID) -> BackgroundJob | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT payload FROM background_jobs WHERE id = ?",
                (str(job_id),),
            ).fetchone()
        return BackgroundJob.model_validate_json(row["payload"]) if row else None

    def list(self, owner_id: UUID | None = None) -> list[BackgroundJob]:
        query = "SELECT payload FROM background_jobs"
        parameters: tuple[str, ...] = ()
        if owner_id is not None:
            query += " WHERE owner_id = ?"
            parameters = (str(owner_id),)
        query += " ORDER BY created_at DESC"
        with closing(self._connect()) as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [BackgroundJob.model_validate_json(row["payload"]) for row in rows]


class SqlAlchemyBackgroundJobStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, job: BackgroundJob) -> None:
        values = _job_values(job)
        with self._engine.begin() as connection:
            if connection.dialect.name == "postgresql":
                statement = postgresql_insert(background_jobs).values(**values)
            elif connection.dialect.name == "sqlite":
                statement = sqlite_insert(background_jobs).values(**values)
            else:
                raise RuntimeError(
                    f"Unsupported database dialect: {connection.dialect.name}"
                )
            connection.execute(
                statement.on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        column: getattr(statement.excluded, column)
                        for column in _JOB_COLUMNS
                        if column != "id"
                    },
                )
            )

    def get(self, job_id: UUID) -> BackgroundJob | None:
        query = sa.select(background_jobs.c.payload).where(
            background_jobs.c.id == str(job_id)
        )
        with self._engine.connect() as connection:
            payload = connection.execute(query).scalar_one_or_none()
        return BackgroundJob.model_validate_json(payload) if payload else None

    def list(self, owner_id: UUID | None = None) -> list[BackgroundJob]:
        query = sa.select(background_jobs.c.payload)
        if owner_id is not None:
            query = query.where(background_jobs.c.owner_id == str(owner_id))
        query = query.order_by(background_jobs.c.created_at.desc())
        with self._engine.connect() as connection:
            payloads = connection.execute(query).scalars().all()
        return [BackgroundJob.model_validate_json(payload) for payload in payloads]


_JOB_COLUMNS = (
    "id",
    "owner_id",
    "status",
    "created_at",
    "updated_at",
    "payload",
)


def _job_values(job: BackgroundJob) -> dict[str, str]:
    return {
        "id": str(job.id),
        "owner_id": str(job.owner_id),
        "status": job.status,
        "created_at": job.created_at.isoformat(),
        "updated_at": utc_now().isoformat(),
        "payload": job.model_dump_json(),
    }
