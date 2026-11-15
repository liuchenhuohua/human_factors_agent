from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url

from app.database_schema import metadata, projects, user_accounts
from app.domain_data_import import (
    DomainDataImporter,
    DomainImportError,
    redacted_database_url,
)


def sqlite_engine(database_path: Path):
    return sa.create_engine(f"sqlite:///{database_path.as_posix()}")


def seed_source(database_path: Path) -> tuple[str, str]:
    engine = sqlite_engine(database_path)
    metadata.create_all(engine)
    user_id = str(uuid4())
    project_id = str(uuid4())
    with engine.begin() as connection:
        connection.execute(
            sa.insert(user_accounts).values(
                id=user_id,
                email="researcher@example.com",
                password_digest="digest",
                is_admin=1,
                created_at="2026-11-15T00:00:00+00:00",
            )
        )
        connection.execute(
            sa.insert(projects).values(
                id=project_id,
                payload='{"name":"legacy project"}',
                updated_at="2026-11-15T00:00:00+00:00",
            )
        )
    engine.dispose()
    return user_id, project_id


def test_dry_run_reports_plan_without_writing_target(tmp_path: Path) -> None:
    source_path = tmp_path / "source.db"
    target_path = tmp_path / "target.db"
    seed_source(source_path)
    target = sqlite_engine(target_path)
    metadata.create_all(target)

    report = DomainDataImporter(source_path, target).run()

    assert report.status == "planned"
    assert report.mode == "dry-run"
    assert report.has_conflicts is False
    assert sum(table.planned_inserts for table in report.tables) == 2
    with target.connect() as connection:
        assert connection.execute(sa.select(sa.func.count()).select_from(projects)).scalar_one() == 0
        assert connection.execute(sa.select(sa.func.count()).select_from(user_accounts)).scalar_one() == 0
    target.dispose()


def test_apply_imports_rows_and_repeated_run_is_idempotent(tmp_path: Path) -> None:
    source_path = tmp_path / "source.db"
    target_path = tmp_path / "target.db"
    user_id, project_id = seed_source(source_path)
    target = sqlite_engine(target_path)
    metadata.create_all(target)
    importer = DomainDataImporter(source_path, target)

    first = importer.run(apply=True)
    second = importer.run(apply=True)

    assert first.status == "imported"
    assert sum(table.inserted_rows for table in first.tables) == 2
    assert sum(table.inserted_rows for table in second.tables) == 0
    assert sum(table.identical_rows for table in second.tables) == 2
    assert first.source_checksum == second.source_checksum
    with target.connect() as connection:
        assert connection.execute(
            sa.select(projects.c.id).where(projects.c.id == project_id)
        ).scalar_one() == project_id
        assert connection.execute(
            sa.select(user_accounts.c.id).where(user_accounts.c.id == user_id)
        ).scalar_one() == user_id
    target.dispose()


def test_conflict_aborts_entire_import_and_redacts_key(tmp_path: Path) -> None:
    source_path = tmp_path / "source.db"
    target_path = tmp_path / "target.db"
    _, project_id = seed_source(source_path)
    target = sqlite_engine(target_path)
    metadata.create_all(target)
    with target.begin() as connection:
        connection.execute(
            sa.insert(projects).values(
                id=project_id,
                payload='{"name":"different target"}',
                updated_at="2026-11-15T00:00:00+00:00",
            )
        )

    report = DomainDataImporter(source_path, target).run(apply=True)

    assert report.status == "conflicts"
    assert report.has_conflicts is True
    assert project_id not in report.to_json()
    with target.connect() as connection:
        assert connection.execute(sa.select(sa.func.count()).select_from(user_accounts)).scalar_one() == 0
    target.dispose()


def test_unique_email_conflict_is_detected_before_insert(tmp_path: Path) -> None:
    source_path = tmp_path / "source.db"
    target_path = tmp_path / "target.db"
    seed_source(source_path)
    target = sqlite_engine(target_path)
    metadata.create_all(target)
    with target.begin() as connection:
        connection.execute(
            sa.insert(user_accounts).values(
                id=str(uuid4()),
                email="researcher@example.com",
                password_digest="different-digest",
                is_admin=0,
                created_at="2026-11-15T01:00:00+00:00",
            )
        )

    report = DomainDataImporter(source_path, target).run(apply=True)

    assert report.status == "conflicts"
    assert report.has_conflicts is True
    target.dispose()


def test_incomplete_target_schema_is_rejected(tmp_path: Path) -> None:
    source_path = tmp_path / "source.db"
    target_path = tmp_path / "target.db"
    seed_source(source_path)
    target = sqlite_engine(target_path)

    with pytest.raises(DomainImportError, match="schema is incomplete"):
        DomainDataImporter(source_path, target).run()
    target.dispose()


def test_database_password_is_redacted_from_report_url() -> None:
    rendered = redacted_database_url(
        make_url("postgresql+psycopg://user:top-secret@localhost/hfa")
    )
    assert "top-secret" not in rendered
    assert "***" in rendered
