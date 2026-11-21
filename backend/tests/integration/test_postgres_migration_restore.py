import os
import sqlite3
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
import sqlalchemy as sa
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from psycopg import sql
from sqlalchemy.engine import make_url

from app.adapters.local_object_storage import LocalObjectStorage
from app.database_migrations import (
    DatabaseMigrationManager,
    normalize_sqlalchemy_database_url,
)
from app.database_schema import metadata, projects
from app.migration_bundle import MigrationBundleBuilder
from app.migration_bundle_restore import MigrationBundleRestorer


pytestmark = pytest.mark.postgres
TEST_POSTGRES_URL = os.getenv("HFA_TEST_POSTGRES_URL")


@pytest.fixture
def isolated_postgres_database() -> tuple[str, str]:
    if not TEST_POSTGRES_URL:
        pytest.skip("HFA_TEST_POSTGRES_URL is not configured")
    base_url = make_url(normalize_sqlalchemy_database_url(TEST_POSTGRES_URL))
    database_name = f"hfa_restore_{uuid4().hex}"
    admin_url = base_url.set(drivername="postgresql").render_as_string(
        hide_password=False
    )
    with psycopg.connect(admin_url, autocommit=True) as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name))
        )

    test_url = base_url.set(database=database_name)
    sqlalchemy_url = test_url.set(
        drivername="postgresql+psycopg"
    ).render_as_string(hide_password=False)
    checkpointer_url = test_url.set(drivername="postgresql").render_as_string(
        hide_password=False
    )
    try:
        yield sqlalchemy_url, checkpointer_url
    finally:
        with psycopg.connect(admin_url, autocommit=True) as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (database_name,),
            )
            connection.execute(
                sql.SQL("DROP DATABASE {}").format(sql.Identifier(database_name))
            )


def test_verified_bundle_restores_to_real_postgres(
    tmp_path: Path,
    isolated_postgres_database: tuple[str, str],
) -> None:
    sqlalchemy_url, checkpointer_url = isolated_postgres_database
    bundle, project_id = _build_source_bundle(tmp_path)
    DatabaseMigrationManager(sqlalchemy_url).upgrade()
    engine = sa.create_engine(sqlalchemy_url, pool_pre_ping=True)
    documents = tmp_path / "restored-documents"
    datasets = tmp_path / "restored-datasets"

    try:
        with PostgresSaver.from_conn_string(checkpointer_url) as checkpointer:
            checkpointer.setup()
            restorer = MigrationBundleRestorer(
                bundle,
                engine,
                checkpointer,
                LocalObjectStorage(documents),
                LocalObjectStorage(datasets),
            )

            restored = restorer.run(apply=True)
            repeated = restorer.run(apply=True)

            assert restored.verification is not None
            assert restored.verification.verified is True
            assert restored.verification.domain_table_rows["projects"] == 1
            assert restored.verification.checkpoints == 2
            assert restored.verification.checkpoint_writes == 3
            assert restored.verification.storage_files == 2
            assert sum(
                table.inserted_rows for table in repeated.domain.tables
            ) == 0
            assert repeated.checkpoints is not None
            assert repeated.checkpoints.imported_checkpoints == 0
            assert repeated.storage.restored_files == 0

            checkpoint = checkpointer.get_tuple(
                {
                    "configurable": {
                        "thread_id": "thread-1",
                        "checkpoint_ns": "",
                        "checkpoint_id": "0002",
                    }
                }
            )
            assert checkpoint is not None
            assert checkpoint.parent_config is not None
            assert checkpoint.parent_config["configurable"]["checkpoint_id"] == "0001"

        with engine.connect() as connection:
            assert connection.execute(
                sa.select(projects.c.id).where(projects.c.id == project_id)
            ).scalar_one() == project_id
            assert connection.execute(
                sa.text("SELECT COUNT(*) FROM checkpoints")
            ).scalar_one() == 2
            assert connection.execute(
                sa.text("SELECT COUNT(*) FROM checkpoint_writes")
            ).scalar_one() == 3
            assert connection.execute(
                sa.text(
                    "SELECT task_path FROM checkpoint_writes "
                    "ORDER BY task_path, idx"
                )
            ).scalars().all() == ["01:first", "01:first", "02:second"]
        assert (documents / "paper.pdf").read_bytes() == b"%PDF-1.7\nsource"
        assert (datasets / "study.csv").read_text(encoding="utf-8") == (
            "id,value\n1,5\n"
        )
    finally:
        engine.dispose()


def _build_source_bundle(tmp_path: Path) -> tuple[Path, str]:
    domain_path = tmp_path / "source-domain.sqlite"
    engine = sa.create_engine(f"sqlite:///{domain_path.as_posix()}")
    metadata.create_all(engine)
    project_id = str(uuid4())
    with engine.begin() as connection:
        connection.execute(
            sa.insert(projects).values(
                id=project_id,
                payload='{"name":"postgres restore"}',
                updated_at="2026-11-16T00:00:00+00:00",
            )
        )
    engine.dispose()

    checkpoint_path = tmp_path / "source-checkpoints.sqlite"
    connection = sqlite3.connect(checkpoint_path)
    saver = SqliteSaver(connection)
    root = {"configurable": {"thread_id": "thread-1", "checkpoint_ns": ""}}
    first = saver.put(root, _checkpoint("0001", 1), {"source": "input", "step": 0}, {})
    saver.put_writes(
        first,
        [("alpha", {"score": 1}), ("beta", [1, 2])],
        "task-a",
        "01:first",
    )
    second = saver.put(
        first,
        _checkpoint("0002", 2),
        {"source": "loop", "step": 1},
        {},
    )
    saver.put_writes(second, [("alpha", {"score": 2})], "task-b", "02:second")
    connection.close()

    source_documents = tmp_path / "source-documents"
    source_datasets = tmp_path / "source-datasets"
    source_documents.mkdir()
    source_datasets.mkdir()
    (source_documents / "paper.pdf").write_bytes(b"%PDF-1.7\nsource")
    (source_datasets / "study.csv").write_text("id,value\n1,5\n", encoding="utf-8")
    bundle = tmp_path / "migration.zip"
    MigrationBundleBuilder(
        domain_path,
        checkpoint_path,
        LocalObjectStorage(source_documents),
        LocalObjectStorage(source_datasets),
    ).build(bundle)
    return bundle, project_id


def _checkpoint(checkpoint_id: str, value: int) -> dict:
    return {
        "v": 4,
        "ts": f"2026-11-16T00:00:0{value}+00:00",
        "id": checkpoint_id,
        "channel_values": {"value": value},
        "channel_versions": {"value": f"version-{value}"},
        "versions_seen": {},
        "updated_channels": ["value"],
    }
