import logging
import sqlite3
from pathlib import Path

from app.adapters.sqlite_project_store import SQLiteProjectStore
from app.database_migrations import (
    DatabaseMigrationManager,
    sqlite_database_url,
)


EXPECTED_TABLES = {
    "alembic_version",
    "projects",
    "evidence_reviews",
    "experiment_plans",
    "study_preparations",
    "dataset_registries",
    "analysis_workspaces",
    "recommendation_reports",
    "user_accounts",
    "auth_sessions",
    "project_owners",
    "background_jobs",
}


def table_names(database_path: Path) -> set[str]:
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    return {row[0] for row in rows}


def column_names(database_path: Path, table: str) -> set[str]:
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return {row[1] for row in rows}


def test_store_initialization_upgrades_a_fresh_database(tmp_path: Path) -> None:
    database_path = tmp_path / "fresh.db"

    SQLiteProjectStore(database_path)

    assert EXPECTED_TABLES <= table_names(database_path)
    manager = DatabaseMigrationManager(sqlite_database_url(database_path))
    assert manager.current_revision() == "20261126_0003"


def test_database_migration_keeps_server_logging_enabled(tmp_path: Path) -> None:
    logger = logging.getLogger("uvicorn.error")
    original_disabled = logger.disabled
    logger.disabled = False
    try:
        DatabaseMigrationManager(
            sqlite_database_url(tmp_path / "logging.db")
        ).upgrade()

        assert logger.disabled is False
    finally:
        logger.disabled = original_disabled


def test_migration_adopts_legacy_tables_without_losing_data(tmp_path: Path) -> None:
    database_path = tmp_path / "legacy.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE projects (
                id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO projects (id, payload, updated_at) VALUES (?, ?, ?)",
            ("legacy-project", "{}", "2026-11-15T00:00:00+00:00"),
        )

    manager = DatabaseMigrationManager(sqlite_database_url(database_path))
    manager.upgrade()

    with sqlite3.connect(database_path) as connection:
        row = connection.execute(
            "SELECT payload FROM projects WHERE id = ?", ("legacy-project",)
        ).fetchone()
    assert row == ("{}",)
    assert EXPECTED_TABLES <= table_names(database_path)
    assert manager.current_revision() == "20261126_0003"


def test_existing_initial_schema_upgrades_to_background_jobs(tmp_path: Path) -> None:
    database_path = tmp_path / "existing.db"
    manager = DatabaseMigrationManager(sqlite_database_url(database_path))
    manager.upgrade("20261115_0001")

    assert "background_jobs" not in table_names(database_path)

    manager.upgrade()

    assert "background_jobs" in table_names(database_path)
    assert {
        "kind",
        "lease_owner",
        "lease_token",
        "lease_expires_at",
        "heartbeat_at",
    } <= column_names(database_path, "background_jobs")
    assert manager.current_revision() == "20261126_0003"


def test_existing_background_jobs_receive_lease_columns(tmp_path: Path) -> None:
    database_path = tmp_path / "existing-jobs.db"
    manager = DatabaseMigrationManager(sqlite_database_url(database_path))
    manager.upgrade("20261123_0002")
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO background_jobs
                (id, owner_id, status, created_at, updated_at, payload)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "job-1",
                "owner-1",
                "queued",
                "2026-11-26T00:00:00+00:00",
                "2026-11-26T00:00:00+00:00",
                '{"id":"00000000-0000-0000-0000-000000000001",'
                '"kind":"migration_bundle",'
                '"owner_id":"00000000-0000-0000-0000-000000000002"}',
            ),
        )

    manager.upgrade()

    with sqlite3.connect(database_path) as connection:
        kind = connection.execute(
            "SELECT kind FROM background_jobs WHERE id = 'job-1'"
        ).fetchone()[0]
    assert kind == "migration_bundle"
