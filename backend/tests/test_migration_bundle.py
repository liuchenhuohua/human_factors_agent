import sqlite3
import zipfile
from contextlib import closing
from io import BytesIO
from pathlib import Path

import pytest

from app.adapters.local_object_storage import LocalObjectStorage
from app.adapters.s3_object_storage import S3ObjectStorage
from app.migration_bundle import (
    MigrationBundleBuilder,
    MigrationBundleError,
    MigrationBundleVerifier,
)


class FakeS3Error(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict] = {}

    def head_object(self, *, Bucket: str, Key: str):
        try:
            stored = self.objects[(Bucket, Key)]
        except KeyError as error:
            raise FakeS3Error("NoSuchKey") from error
        return {
            "ContentLength": len(stored["content"]),
            "Metadata": stored["metadata"],
        }

    def get_object(self, *, Bucket: str, Key: str):
        try:
            stored = self.objects[(Bucket, Key)]
        except KeyError as error:
            raise FakeS3Error("NoSuchKey") from error
        return {"Body": BytesIO(stored["content"])}

    def list_objects_v2(self, **kwargs):
        prefix = str(kwargs.get("Prefix", ""))
        keys = sorted(
            key
            for bucket, key in self.objects
            if bucket == kwargs["Bucket"] and key.startswith(prefix)
        )
        return {
            "Contents": [{"Key": key} for key in keys],
            "IsTruncated": False,
        }

    def put_object(self, **kwargs):
        identity = (kwargs["Bucket"], kwargs["Key"])
        if kwargs.get("IfNoneMatch") == "*" and identity in self.objects:
            raise FakeS3Error("PreconditionFailed")
        body = kwargs["Body"]
        self.objects[identity] = {
            "content": body.read() if hasattr(body, "read") else bytes(body),
            "metadata": dict(kwargs["Metadata"]),
        }
        return {}

    def delete_object(self, *, Bucket: str, Key: str):
        self.objects.pop((Bucket, Key), None)
        return {}


class StreamingReadStorage(LocalObjectStorage):
    def read(self, key: str) -> bytes:
        raise AssertionError(f"migration export buffered object {key}")


def create_domain_database(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode = WAL")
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
        ("project-1", "{}", "2026-11-16T00:00:00+00:00"),
    )
    connection.commit()
    return connection


def create_checkpoint_database(path: Path) -> None:
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(
            """
            CREATE TABLE checkpoints (
                thread_id TEXT NOT NULL,
                checkpoint_ns TEXT NOT NULL DEFAULT '',
                checkpoint_id TEXT NOT NULL,
                checkpoint BLOB,
                PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
            )
            """
        )
        connection.execute(
            "INSERT INTO checkpoints VALUES (?, ?, ?, ?)",
            ("thread-1", "", "checkpoint-1", b"checkpoint"),
        )
        connection.commit()


def build_fixture_bundle(tmp_path: Path) -> tuple[Path, object]:
    domain_path = tmp_path / "domain.db"
    checkpoint_path = tmp_path / "checkpoints.db"
    documents = tmp_path / "uploads"
    datasets = tmp_path / "datasets"
    documents.mkdir()
    datasets.mkdir()
    (documents / "paper.pdf").write_bytes(b"%PDF-1.7\nresearch")
    (datasets / "study.csv").write_text("participant,outcome\n1,4\n", encoding="utf-8")
    open_domain_connection = create_domain_database(domain_path)
    create_checkpoint_database(checkpoint_path)
    bundle_path = tmp_path / "migration.zip"
    try:
        manifest = MigrationBundleBuilder(
            domain_path,
            checkpoint_path,
            StreamingReadStorage(documents),
            StreamingReadStorage(datasets),
        ).build(bundle_path)
    finally:
        open_domain_connection.close()
    return bundle_path, manifest


def test_bundle_uses_consistent_sqlite_backup_and_verifies_payload(
    tmp_path: Path,
) -> None:
    bundle_path, manifest = build_fixture_bundle(tmp_path)

    report = MigrationBundleVerifier().verify(bundle_path)

    assert report.valid is True
    assert report.files_verified == 4
    assert report.total_bytes == manifest.total_bytes
    assert report.database_tables_verified == 2
    database_rows = {
        database.role: database.table_rows for database in manifest.databases
    }
    assert database_rows["domain"] == {"projects": 1}
    assert database_rows["langgraph-checkpoints"] == {"checkpoints": 1}
    assert {record.path for record in manifest.files} == {
        "databases/domain.sqlite",
        "databases/checkpoints.sqlite",
        "documents/paper.pdf",
        "datasets/study.csv",
    }


def test_bundle_exports_documents_and_datasets_from_s3_storage(
    tmp_path: Path,
) -> None:
    domain_path = tmp_path / "domain.db"
    connection = create_domain_database(domain_path)
    connection.close()
    client = FakeS3Client()
    documents = S3ObjectStorage(client, "research", prefix="team/documents")
    datasets = S3ObjectStorage(client, "research", prefix="team/datasets")
    documents.write("project/paper.pdf", b"%PDF-1.7\nremote")
    datasets.write("project/study.csv", b"participant,outcome\n1,4\n")

    bundle_path = tmp_path / "s3-migration.zip"
    manifest = MigrationBundleBuilder(
        domain_path,
        tmp_path / "missing-checkpoints.db",
        documents,
        datasets,
    ).build(bundle_path)

    assert {record.path for record in manifest.files} == {
        "databases/domain.sqlite",
        "documents/project/paper.pdf",
        "datasets/project/study.csv",
    }
    assert MigrationBundleVerifier().verify(bundle_path).valid is True


def test_builder_refuses_to_replace_existing_bundle(tmp_path: Path) -> None:
    bundle_path, _ = build_fixture_bundle(tmp_path)
    domain_path = tmp_path / "another.db"
    connection = create_domain_database(domain_path)
    connection.close()

    with pytest.raises(MigrationBundleError, match="already exists"):
        MigrationBundleBuilder(
            domain_path,
            tmp_path / "missing-checkpoints.db",
            LocalObjectStorage(tmp_path / "missing-documents"),
            LocalObjectStorage(tmp_path / "missing-datasets"),
        ).build(bundle_path)


def test_verifier_rejects_tampered_file(tmp_path: Path) -> None:
    bundle_path, _ = build_fixture_bundle(tmp_path)
    tampered_path = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle_path) as source, zipfile.ZipFile(
        tampered_path, "w"
    ) as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename == "documents/paper.pdf":
                content = b"tampered"
            target.writestr(info, content)

    with pytest.raises(MigrationBundleError, match="checksum mismatch"):
        MigrationBundleVerifier().verify(tampered_path)


def test_verifier_rejects_unsafe_archive_path(tmp_path: Path) -> None:
    bundle_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(bundle_path, "w") as archive:
        archive.writestr("../escape.txt", b"unsafe")

    with pytest.raises(MigrationBundleError, match="Unsafe path"):
        MigrationBundleVerifier().verify(bundle_path)


def test_checkpoint_database_is_optional(tmp_path: Path) -> None:
    domain_path = tmp_path / "domain.db"
    connection = create_domain_database(domain_path)
    connection.close()
    bundle_path = tmp_path / "without-checkpoints.zip"

    manifest = MigrationBundleBuilder(
        domain_path,
        tmp_path / "missing.db",
        LocalObjectStorage(tmp_path / "missing-documents"),
        LocalObjectStorage(tmp_path / "missing-datasets"),
    ).build(bundle_path)

    assert [database.role for database in manifest.databases] == ["domain"]
    assert MigrationBundleVerifier().verify(bundle_path).valid is True
