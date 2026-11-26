from datetime import timedelta
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.adapters.postgres_stores import (
    PostgresIdentityStore,
    PostgresProjectStore,
)
from app.adapters.background_job_stores import SqlAlchemyBackgroundJobStore
from app.adapters.project_write_lock import (
    PostgresProjectWriteLock,
    project_advisory_lock_key,
)
from app.config import Settings
from app.database_migrations import (
    DatabaseMigrationManager,
    normalize_sqlalchemy_database_url,
)
from app.database_schema import metadata
from app.domain.project import Project, ProjectIntake, utc_now
from app.domain.jobs import BackgroundJob, JobProgressEvent
from app.persistence import (
    PersistenceConfigurationError,
    build_persistence,
)


@pytest.fixture
def sql_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def test_postgres_project_adapter_round_trips_domain_models(sql_engine) -> None:
    store = PostgresProjectStore(sql_engine)
    project = Project(
        intake=ProjectIntake(
            name="告警遗漏研究",
            pain_point="夜班操作员经常遗漏需要及时处理的重要告警",
            population="控制室操作员",
            context="连续十二小时夜班",
        )
    )

    store.save(project)
    restored = store.get(project.id)

    assert restored == project
    assert store.list() == [project]


def test_postgres_identity_adapter_preserves_account_and_owner_rules(
    sql_engine,
) -> None:
    store = PostgresIdentityStore(sql_engine)
    first = store.create_account("first@example.com", "digest-1")
    second = store.create_account("second@example.com", "digest-2")

    assert first.is_admin is True
    assert second.is_admin is False
    assert store.find_by_email(first.email) == first
    account = store.get_account(second.id)
    assert account is not None
    assert account.id == second.id
    assert account.email == second.email
    assert account.is_admin is False

    with pytest.raises(ValueError, match="already exists"):
        store.create_account(first.email, "another-digest")

    expires_at = utc_now() + timedelta(hours=1)
    store.save_session("token-digest", first.id, expires_at)
    session = store.get_session("token-digest")
    assert session is not None
    assert session.user_id == first.id
    assert session.expires_at == expires_at
    store.delete_session("token-digest")
    assert store.get_session("token-digest") is None

    project_id = uuid4()
    store.assign_project(project_id, first.id)
    assert store.claim_project_if_unowned(project_id, first.id) is True
    assert store.claim_project_if_unowned(project_id, second.id) is False
    assert store.project_ids(first.id) == {project_id}
    with pytest.raises(PermissionError, match="another account"):
        store.assign_project(project_id, second.id)


def test_sqlalchemy_background_job_adapter_round_trips_events(sql_engine) -> None:
    identity = PostgresIdentityStore(sql_engine)
    owner = identity.create_account("jobs@example.com", "digest")
    store = SqlAlchemyBackgroundJobStore(sql_engine)
    job = BackgroundJob(
        kind="migration_bundle",
        owner_id=owner.id,
        status="running",
        progress=35,
        message="Database snapshots created",
        started_at=utc_now(),
        events=[
            JobProgressEvent(
                sequence=1,
                progress=35,
                message="Database snapshots created",
            )
        ],
    )

    store.save(job)
    restored = store.get(job.id)

    assert restored == job
    assert store.list(owner.id) == [job]
    assert store.list(uuid4()) == []


def test_sqlalchemy_background_job_adapter_fences_expired_leases(sql_engine) -> None:
    identity = PostgresIdentityStore(sql_engine)
    owner = identity.create_account("leases@example.com", "digest")
    store = SqlAlchemyBackgroundJobStore(sql_engine)
    job = BackgroundJob(kind="migration_bundle", owner_id=owner.id)
    store.save(job)
    now = utc_now()

    first = store.claim(
        "worker-1",
        {job.kind},
        now=now,
        lease_expires_at=now + timedelta(seconds=30),
    )
    assert first is not None
    assert store.claim(
        "worker-2",
        {job.kind},
        now=now + timedelta(seconds=20),
        lease_expires_at=now + timedelta(seconds=50),
    ) is None

    replacement = store.claim(
        "worker-2",
        {job.kind},
        now=now + timedelta(seconds=31),
        lease_expires_at=now + timedelta(seconds=61),
    )

    assert replacement is not None
    assert replacement.token == 2
    assert store.save_claimed(
        first,
        first.job.model_copy(update={"status": "failed"}),
    ) is False
    assert store.save_claimed(
        replacement,
        replacement.job.model_copy(
            update={"status": "succeeded", "attempt": replacement.token}
        ),
    ) is True


def test_persistence_factory_defaults_to_sqlite(tmp_path: Path) -> None:
    bundle = build_persistence(
        Settings(
            database_path=tmp_path / "local.db",
            checkpoint_database_path=tmp_path / "checkpoints.db",
        )
    )
    try:
        assert bundle.backend == "sqlite"
        assert bundle.project_store.__class__.__name__ == "SQLiteProjectStore"
        assert (
            bundle.background_job_store.__class__.__name__
            == "SQLiteBackgroundJobStore"
        )
    finally:
        bundle.close()


def test_persistence_factory_selects_postgres_without_exposing_password(
    monkeypatch,
) -> None:
    monkeypatch.setattr(DatabaseMigrationManager, "upgrade", lambda self: None)
    bundle = build_persistence(
        Settings(database_url="postgresql://researcher:secret@localhost/hfa")
    )
    try:
        assert bundle.backend == "postgresql"
        assert bundle.project_store.__class__.__name__ == "PostgresProjectStore"
        assert (
            bundle.background_job_store.__class__.__name__
            == "SqlAlchemyBackgroundJobStore"
        )
        assert bundle.project_write_lock.__class__.__name__ == "PostgresProjectWriteLock"
        assert "secret" not in repr(bundle)
    finally:
        bundle.close()


def test_persistence_factory_rejects_non_postgres_database_url() -> None:
    with pytest.raises(PersistenceConfigurationError, match="PostgreSQL"):
        build_persistence(Settings(database_url="sqlite:///unexpected.db"))


@pytest.mark.parametrize(
    ("provided", "normalized"),
    [
        (
            "postgresql://user:pass@localhost/hfa",
            "postgresql+psycopg://user:pass@localhost/hfa",
        ),
        (
            "postgres://user:pass@localhost/hfa",
            "postgresql+psycopg://user:pass@localhost/hfa",
        ),
        (
            "postgresql+psycopg://user:pass@localhost/hfa",
            "postgresql+psycopg://user:pass@localhost/hfa",
        ),
    ],
)
def test_postgres_urls_select_the_psycopg_driver(
    provided: str,
    normalized: str,
) -> None:
    assert normalize_sqlalchemy_database_url(provided) == normalized


def test_postgres_project_lock_uses_stable_transaction_advisory_key() -> None:
    project_id = uuid4()
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    lock = PostgresProjectWriteLock(engine)

    with lock.hold(project_id):
        pass

    statement, parameters = connection.execute.call_args.args
    assert "pg_advisory_xact_lock" in str(statement)
    assert parameters == {"lock_key": project_advisory_lock_key(project_id)}
    assert -(2**63) <= parameters["lock_key"] < 2**63
    assert project_advisory_lock_key(project_id) == project_advisory_lock_key(
        project_id
    )
