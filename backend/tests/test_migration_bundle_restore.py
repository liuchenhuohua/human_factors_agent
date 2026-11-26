import sqlite3
from pathlib import Path
from uuid import uuid4

import sqlalchemy as sa
from langgraph.checkpoint.sqlite import SqliteSaver

from app.adapters.local_object_storage import LocalObjectStorage
from app.checkpoint_data_import import CheckpointDataImporter
from app.database_schema import metadata, projects
from app.migration_bundle import MigrationBundleBuilder
from app.migration_bundle_restore import MigrationBundleRestorer


class StreamingWriteStorage(LocalObjectStorage):
    def write(self, *args, **kwargs):
        raise AssertionError("migration restore buffered an object")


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


def _create_checkpoint_history(path: Path) -> None:
    connection = sqlite3.connect(path)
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


def _sqlite_engine(path: Path) -> sa.Engine:
    return sa.create_engine(f"sqlite:///{path.as_posix()}")


def test_checkpoint_import_preserves_parents_writes_and_task_paths(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source-checkpoints.sqlite"
    _create_checkpoint_history(source_path)
    target_connection = sqlite3.connect(":memory:")
    target = SqliteSaver(target_connection)
    importer = CheckpointDataImporter(source_path, target)

    dry_run = importer.run()
    applied = importer.run(apply=True)
    repeated = importer.run(apply=True)

    assert dry_run.planned_checkpoints == 2
    assert applied.imported_checkpoints == 2
    assert repeated.imported_checkpoints == 0
    assert repeated.identical_checkpoints == 2
    second = target.get_tuple(
        {
            "configurable": {
                "thread_id": "thread-1",
                "checkpoint_ns": "",
                "checkpoint_id": "0002",
            }
        }
    )
    assert second is not None
    assert second.parent_config["configurable"]["checkpoint_id"] == "0001"
    task_paths = target_connection.execute(
        "SELECT task_path FROM writes ORDER BY task_path"
    ).fetchall()
    assert task_paths == [("01:first",), ("01:first",), ("02:second",)]
    target_connection.close()


def test_checkpoint_conflict_prevents_all_new_writes(tmp_path: Path) -> None:
    source_path = tmp_path / "source-checkpoints.sqlite"
    _create_checkpoint_history(source_path)
    target_connection = sqlite3.connect(":memory:")
    target = SqliteSaver(target_connection)
    root = {"configurable": {"thread_id": "thread-1", "checkpoint_ns": ""}}
    target.put(root, _checkpoint("0001", 99), {"source": "input", "step": 0}, {})

    report = CheckpointDataImporter(source_path, target).run(apply=True)

    assert report.status == "conflicts"
    assert report.imported_checkpoints == 0
    assert len(report.conflict_fingerprints) == 1
    assert target.get_tuple(
        {
            "configurable": {
                "thread_id": "thread-1",
                "checkpoint_ns": "",
                "checkpoint_id": "0002",
            }
        }
    ) is None
    target_connection.close()


def test_full_bundle_restore_is_dry_run_safe_and_idempotent(tmp_path: Path) -> None:
    source_domain = tmp_path / "source-domain.sqlite"
    source_engine = _sqlite_engine(source_domain)
    metadata.create_all(source_engine)
    project_id = str(uuid4())
    with source_engine.begin() as connection:
        connection.execute(
            sa.insert(projects).values(
                id=project_id,
                payload='{"name":"migration test"}',
                updated_at="2026-11-16T00:00:00+00:00",
            )
        )
    source_engine.dispose()
    source_checkpoints = tmp_path / "source-checkpoints.sqlite"
    _create_checkpoint_history(source_checkpoints)
    source_documents = tmp_path / "source-documents"
    source_datasets = tmp_path / "source-datasets"
    source_documents.mkdir()
    source_datasets.mkdir()
    (source_documents / "paper.pdf").write_bytes(b"%PDF-1.7\nsource")
    (source_datasets / "study.csv").write_text("id,value\n1,5\n", encoding="utf-8")
    bundle = tmp_path / "migration.zip"
    MigrationBundleBuilder(
        source_domain,
        source_checkpoints,
        LocalObjectStorage(source_documents),
        LocalObjectStorage(source_datasets),
    ).build(bundle)

    target_engine = _sqlite_engine(tmp_path / "target-domain.sqlite")
    metadata.create_all(target_engine)
    target_connection = sqlite3.connect(":memory:")
    target_checkpointer = SqliteSaver(target_connection)
    target_documents = tmp_path / "target-documents"
    target_datasets = tmp_path / "target-datasets"
    restorer = MigrationBundleRestorer(
        bundle,
        target_engine,
        target_checkpointer,
        StreamingWriteStorage(target_documents),
        StreamingWriteStorage(target_datasets),
    )

    planned = restorer.run()
    with target_engine.connect() as connection:
        assert connection.execute(sa.select(sa.func.count()).select_from(projects)).scalar_one() == 0
    assert not target_documents.exists()
    assert planned.status == "planned"

    restored = restorer.run(apply=True)
    repeated = restorer.run(apply=True)

    assert restored.status == "restored"
    assert restored.storage.restored_files == 2
    assert restored.verification is not None
    assert restored.verification.verified is True
    assert restored.verification.domain_table_rows["projects"] == 1
    assert restored.verification.checkpoints == 2
    assert restored.verification.checkpoint_writes == 3
    assert restored.verification.storage_files == 2
    assert repeated.storage.restored_files == 0
    assert repeated.storage.identical_files == 2
    assert repeated.verification is not None
    assert repeated.verification.verified is True
    with target_engine.connect() as connection:
        assert connection.execute(
            sa.select(projects.c.id).where(projects.c.id == project_id)
        ).scalar_one() == project_id
    assert (target_documents / "paper.pdf").read_bytes() == b"%PDF-1.7\nsource"
    assert (target_datasets / "study.csv").read_text(encoding="utf-8") == "id,value\n1,5\n"
    target_connection.close()
    target_engine.dispose()


def test_storage_conflict_blocks_domain_and_checkpoint_restore(tmp_path: Path) -> None:
    source_domain = tmp_path / "source-domain.sqlite"
    source_engine = _sqlite_engine(source_domain)
    metadata.create_all(source_engine)
    with source_engine.begin() as connection:
        connection.execute(
            sa.insert(projects).values(
                id=str(uuid4()),
                payload="{}",
                updated_at="2026-11-16T00:00:00+00:00",
            )
        )
    source_engine.dispose()
    source_checkpoints = tmp_path / "source-checkpoints.sqlite"
    _create_checkpoint_history(source_checkpoints)
    source_documents = tmp_path / "source-documents"
    source_documents.mkdir()
    (source_documents / "paper.pdf").write_bytes(b"source")
    bundle = tmp_path / "migration.zip"
    MigrationBundleBuilder(
        source_domain,
        source_checkpoints,
        LocalObjectStorage(source_documents),
        LocalObjectStorage(tmp_path / "no-datasets"),
    ).build(bundle)

    target_engine = _sqlite_engine(tmp_path / "target-domain.sqlite")
    metadata.create_all(target_engine)
    target_connection = sqlite3.connect(":memory:")
    target_checkpointer = SqliteSaver(target_connection)
    target_documents = tmp_path / "target-documents"
    target_documents.mkdir()
    (target_documents / "paper.pdf").write_bytes(b"different")

    report = MigrationBundleRestorer(
        bundle,
        target_engine,
        target_checkpointer,
        LocalObjectStorage(target_documents),
        LocalObjectStorage(tmp_path / "target-datasets"),
    ).run(apply=True)

    assert report.status == "conflicts"
    assert report.verification is None
    assert report.storage.conflict_paths == ["documents/paper.pdf"]
    with target_engine.connect() as connection:
        assert connection.execute(sa.select(sa.func.count()).select_from(projects)).scalar_one() == 0
    assert list(target_checkpointer.list(None)) == []
    target_connection.close()
    target_engine.dispose()
