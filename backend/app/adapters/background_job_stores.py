import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from threading import Lock
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine

from app.database_migrations import ensure_sqlite_database_schema
from app.database_schema import background_jobs
from app.domain.job_ports import BackgroundJobLease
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
                    f"""
                    INSERT INTO background_jobs ({', '.join(_JOB_COLUMNS)})
                    VALUES ({', '.join('?' for _ in _JOB_COLUMNS)})
                    ON CONFLICT(id) DO UPDATE SET
                        owner_id = excluded.owner_id,
                        kind = excluded.kind,
                        status = excluded.status,
                        created_at = excluded.created_at,
                        updated_at = excluded.updated_at,
                        payload = excluded.payload
                    """,
                    tuple(values[column] for column in _JOB_COLUMNS),
                )

    def claim(
        self,
        worker_id: str,
        kinds: set[str],
        *,
        now: datetime,
        lease_expires_at: datetime,
        job_id: UUID | None = None,
    ) -> BackgroundJobLease | None:
        if not kinds:
            return None
        placeholders = ", ".join("?" for _ in kinds)
        conditions = [f"kind IN ({placeholders})"]
        parameters: list[str] = [*sorted(kinds)]
        conditions.append(
            "(status = 'queued' OR "
            "(status = 'running' AND "
            "(lease_expires_at IS NULL OR lease_expires_at <= ?)))"
        )
        parameters.append(now.isoformat())
        if job_id is not None:
            conditions.append("id = ?")
            parameters.append(str(job_id))

        with self._lock, closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT id, status, lease_token, payload FROM background_jobs "
                f"WHERE {' AND '.join(conditions)} "
                "ORDER BY created_at ASC LIMIT 1",
                tuple(parameters),
            ).fetchone()
            if row is None:
                connection.commit()
                return None
            token = int(row["lease_token"]) + 1
            updated = connection.execute(
                """
                UPDATE background_jobs
                SET status = 'running', lease_owner = ?, lease_token = ?,
                    lease_expires_at = ?, heartbeat_at = ?, updated_at = ?
                WHERE id = ? AND lease_token = ?
                """,
                (
                    worker_id,
                    token,
                    lease_expires_at.isoformat(),
                    now.isoformat(),
                    now.isoformat(),
                    row["id"],
                    row["lease_token"],
                ),
            ).rowcount
            connection.commit()
        if updated != 1:
            return None
        return BackgroundJobLease(
            job=BackgroundJob.model_validate_json(row["payload"]),
            worker_id=worker_id,
            token=token,
            resumed=row["status"] == "running",
        )

    def save_claimed(
        self,
        lease: BackgroundJobLease,
        job: BackgroundJob,
    ) -> bool:
        values = _job_values(job)
        terminal = job.status in {"succeeded", "failed"}
        lease_update = (
            ", lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL"
            if terminal
            else ""
        )
        with self._lock, closing(self._connect()) as connection:
            with connection:
                updated = connection.execute(
                    f"""
                    UPDATE background_jobs
                    SET owner_id = ?, kind = ?, status = ?, created_at = ?,
                        updated_at = ?, payload = ?{lease_update}
                    WHERE id = ? AND lease_owner = ? AND lease_token = ?
                    """,
                    (
                        values["owner_id"],
                        values["kind"],
                        values["status"],
                        values["created_at"],
                        values["updated_at"],
                        values["payload"],
                        values["id"],
                        lease.worker_id,
                        lease.token,
                    ),
                ).rowcount
        return updated == 1

    def heartbeat(
        self,
        lease: BackgroundJobLease,
        *,
        now: datetime,
        lease_expires_at: datetime,
    ) -> bool:
        with self._lock, closing(self._connect()) as connection:
            with connection:
                updated = connection.execute(
                    """
                    UPDATE background_jobs
                    SET heartbeat_at = ?, lease_expires_at = ?, updated_at = ?
                    WHERE id = ? AND status = 'running'
                        AND lease_owner = ? AND lease_token = ?
                    """,
                    (
                        now.isoformat(),
                        lease_expires_at.isoformat(),
                        now.isoformat(),
                        str(lease.job.id),
                        lease.worker_id,
                        lease.token,
                    ),
                ).rowcount
        return updated == 1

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

    def claim(
        self,
        worker_id: str,
        kinds: set[str],
        *,
        now: datetime,
        lease_expires_at: datetime,
        job_id: UUID | None = None,
    ) -> BackgroundJobLease | None:
        if not kinds:
            return None
        claimable = sa.or_(
            background_jobs.c.status == "queued",
            sa.and_(
                background_jobs.c.status == "running",
                sa.or_(
                    background_jobs.c.lease_expires_at.is_(None),
                    background_jobs.c.lease_expires_at <= now.isoformat(),
                ),
            ),
        )
        query = (
            sa.select(
                background_jobs.c.id,
                background_jobs.c.status,
                background_jobs.c.lease_token,
                background_jobs.c.payload,
            )
            .where(background_jobs.c.kind.in_(sorted(kinds)), claimable)
            .order_by(background_jobs.c.created_at.asc())
            .limit(1)
        )
        if job_id is not None:
            query = query.where(background_jobs.c.id == str(job_id))

        with self._engine.begin() as connection:
            if connection.dialect.name == "postgresql":
                query = query.with_for_update(skip_locked=True)
            row = connection.execute(query).mappings().first()
            if row is None:
                return None
            token = int(row["lease_token"]) + 1
            updated = connection.execute(
                sa.update(background_jobs)
                .where(
                    background_jobs.c.id == row["id"],
                    background_jobs.c.lease_token == row["lease_token"],
                )
                .values(
                    status="running",
                    lease_owner=worker_id,
                    lease_token=token,
                    lease_expires_at=lease_expires_at.isoformat(),
                    heartbeat_at=now.isoformat(),
                    updated_at=now.isoformat(),
                )
            ).rowcount
        if updated != 1:
            return None
        return BackgroundJobLease(
            job=BackgroundJob.model_validate_json(row["payload"]),
            worker_id=worker_id,
            token=token,
            resumed=row["status"] == "running",
        )

    def save_claimed(
        self,
        lease: BackgroundJobLease,
        job: BackgroundJob,
    ) -> bool:
        values = _job_values(job)
        if job.status in {"succeeded", "failed"}:
            values.update(
                lease_owner=None,
                lease_expires_at=None,
                heartbeat_at=None,
            )
        with self._engine.begin() as connection:
            updated = connection.execute(
                sa.update(background_jobs)
                .where(
                    background_jobs.c.id == str(job.id),
                    background_jobs.c.lease_owner == lease.worker_id,
                    background_jobs.c.lease_token == lease.token,
                )
                .values(**values)
            ).rowcount
        return updated == 1

    def heartbeat(
        self,
        lease: BackgroundJobLease,
        *,
        now: datetime,
        lease_expires_at: datetime,
    ) -> bool:
        with self._engine.begin() as connection:
            updated = connection.execute(
                sa.update(background_jobs)
                .where(
                    background_jobs.c.id == str(lease.job.id),
                    background_jobs.c.status == "running",
                    background_jobs.c.lease_owner == lease.worker_id,
                    background_jobs.c.lease_token == lease.token,
                )
                .values(
                    heartbeat_at=now.isoformat(),
                    lease_expires_at=lease_expires_at.isoformat(),
                    updated_at=now.isoformat(),
                )
            ).rowcount
        return updated == 1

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
    "kind",
    "status",
    "created_at",
    "updated_at",
    "payload",
)


def _job_values(job: BackgroundJob) -> dict[str, str]:
    return {
        "id": str(job.id),
        "owner_id": str(job.owner_id),
        "kind": job.kind,
        "status": job.status,
        "created_at": job.created_at.isoformat(),
        "updated_at": utc_now().isoformat(),
        "payload": job.model_dump_json(),
    }
