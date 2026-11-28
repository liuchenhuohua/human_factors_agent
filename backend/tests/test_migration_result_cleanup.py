import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from app.domain.jobs import BackgroundJob
from app.migration_result_cleanup import MigrationResultCleaner


NOW = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)


def filename(job_id, attempt: int) -> str:
    return f"human-factors-migration-{job_id}-attempt-{attempt}.zip"


def write_result(root: Path, name: str, *, age: timedelta) -> Path:
    path = root / name
    path.write_bytes(b"zip")
    timestamp = (NOW - age).timestamp()
    os.utime(path, (timestamp, timestamp))
    return path


def test_cleanup_protects_active_and_recent_results_and_removes_expired_files(
    tmp_path: Path,
) -> None:
    root = tmp_path / "migrations"
    root.mkdir()
    owner_id = uuid4()
    active = BackgroundJob(
        kind="migration_bundle",
        owner_id=owner_id,
        status="running",
        attempt=2,
    )
    recent = BackgroundJob(
        kind="migration_bundle",
        owner_id=owner_id,
        status="succeeded",
        attempt=1,
        finished_at=NOW - timedelta(days=5),
        result={"filename": filename(uuid4(), 1)},
    )
    expired = BackgroundJob(
        kind="migration_bundle",
        owner_id=owner_id,
        status="succeeded",
        attempt=1,
        finished_at=NOW - timedelta(days=31),
        result={"filename": filename(uuid4(), 1)},
    )
    active_path = write_result(
        root,
        filename(active.id, active.attempt),
        age=timedelta(days=90),
    )
    recent_path = write_result(
        root,
        str(recent.result["filename"]),
        age=timedelta(days=90),
    )
    expired_path = write_result(
        root,
        str(expired.result["filename"]),
        age=timedelta(minutes=1),
    )
    old_orphan = write_result(
        root,
        filename(uuid4(), 3),
        age=timedelta(hours=2),
    )
    young_orphan = write_result(
        root,
        filename(uuid4(), 4),
        age=timedelta(minutes=30),
    )
    unrelated = write_result(root, "notes.zip", age=timedelta(days=90))

    report = MigrationResultCleaner(root).run(
        [active, recent, expired],
        now=NOW,
    )

    assert report.scanned_files == 5
    assert report.deleted_files == 2
    assert report.retained_files == 3
    assert report.failures == []
    assert active_path.exists()
    assert recent_path.exists()
    assert young_orphan.exists()
    assert unrelated.exists()
    assert not expired_path.exists()
    assert not old_orphan.exists()


def test_cleanup_does_not_create_a_missing_export_directory(tmp_path: Path) -> None:
    root = tmp_path / "missing"

    report = MigrationResultCleaner(root).run([], now=NOW)

    assert report.scanned_files == 0
    assert report.deleted_files == 0
    assert not root.exists()
