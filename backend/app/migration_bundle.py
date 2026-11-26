import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
import zipfile
from collections.abc import Callable
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, Field

from app.object_storage import ObjectStorage


MANIFEST_PATH = "manifest.json"


class MigrationBundleError(RuntimeError):
    pass


class BundleFileRecord(BaseModel):
    path: str
    category: str
    size: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DatabaseSnapshotRecord(BaseModel):
    path: str
    role: str
    table_rows: dict[str, int]


class MigrationBundleManifest(BaseModel):
    format_version: Literal[1] = 1
    created_at: datetime
    files: list[BundleFileRecord]
    databases: list[DatabaseSnapshotRecord]
    total_bytes: int = Field(ge=0)


class BundleVerificationReport(BaseModel):
    valid: bool
    files_verified: int
    total_bytes: int
    database_tables_verified: int


class MigrationBundleBuilder:
    def __init__(
        self,
        domain_database_path: Path,
        checkpoint_database_path: Path,
        document_storage: ObjectStorage,
        dataset_storage: ObjectStorage,
    ) -> None:
        self._domain_database_path = domain_database_path.expanduser().resolve()
        self._checkpoint_database_path = (
            checkpoint_database_path.expanduser().resolve()
        )
        self._document_storage = document_storage
        self._dataset_storage = dataset_storage

    def build(
        self,
        output_path: Path,
        *,
        overwrite: bool = False,
        progress: Callable[[int, str], None] | None = None,
    ) -> MigrationBundleManifest:
        output_path = output_path.expanduser().resolve()
        if output_path.exists() and not overwrite:
            raise MigrationBundleError(
                f"Migration bundle already exists: {output_path}"
            )
        if not self._domain_database_path.is_file():
            raise MigrationBundleError(
                f"Domain database does not exist: {self._domain_database_path}"
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        report = progress or (lambda _value, _message: None)
        report(5, "Preparing migration snapshot")
        with tempfile.TemporaryDirectory(
            prefix="hfa-migration-",
            dir=output_path.parent,
        ) as temporary_directory:
            staging = Path(temporary_directory) / "payload"
            staging.mkdir()
            database_records = self._snapshot_databases(staging)
            report(35, "Database snapshots created")
            self._copy_storage(
                self._document_storage,
                staging / "documents",
            )
            report(55, "Documents exported")
            self._copy_storage(
                self._dataset_storage,
                staging / "datasets",
            )
            report(75, "Datasets exported")
            file_records = _inventory_payload(staging)
            manifest = MigrationBundleManifest(
                created_at=datetime.now(timezone.utc),
                files=file_records,
                databases=database_records,
                total_bytes=sum(record.size for record in file_records),
            )
            (staging / MANIFEST_PATH).write_text(
                manifest.model_dump_json(indent=2) + "\n",
                encoding="utf-8",
            )
            report(85, "Manifest created")
            temporary_archive = Path(temporary_directory) / "bundle.zip"
            _write_archive(staging, temporary_archive)
            report(95, "Archive created")
            if output_path.exists() and not overwrite:
                raise MigrationBundleError(
                    f"Migration bundle already exists: {output_path}"
                )
            os.replace(temporary_archive, output_path)
        return manifest

    def _snapshot_databases(
        self,
        staging: Path,
    ) -> list[DatabaseSnapshotRecord]:
        database_directory = staging / "databases"
        database_directory.mkdir()
        records = [
            _backup_sqlite_database(
                self._domain_database_path,
                database_directory / "domain.sqlite",
                role="domain",
            )
        ]
        if self._checkpoint_database_path.is_file():
            records.append(
                _backup_sqlite_database(
                    self._checkpoint_database_path,
                    database_directory / "checkpoints.sqlite",
                    role="langgraph-checkpoints",
                )
            )
        return records

    @staticmethod
    def _copy_storage(storage: ObjectStorage, destination_root: Path) -> None:
        objects = storage.list()
        if not objects:
            return
        keys = [item.key for item in objects]
        if len(keys) != len(set(keys)):
            raise MigrationBundleError("Object storage returned duplicate keys")
        destination_root.mkdir(parents=True, exist_ok=True)
        for item in sorted(objects, key=lambda current: current.key):
            destination_path = destination_root.joinpath(
                *PurePosixPath(item.key).parts
            )
            if not destination_path.resolve().is_relative_to(destination_root):
                raise MigrationBundleError(
                    f"Object key escaped migration staging: {item.key}"
                )
            destination_path.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            size = 0
            try:
                with destination_path.open("xb") as destination:
                    for chunk in storage.iter_bytes(item.key):
                        size += len(chunk)
                        digest.update(chunk)
                        destination.write(chunk)
            except Exception:
                destination_path.unlink(missing_ok=True)
                raise
            if size != item.size or digest.hexdigest() != item.sha256:
                destination_path.unlink(missing_ok=True)
                raise MigrationBundleError(
                    f"Object changed while creating migration bundle: {item.key}"
                )


class MigrationBundleVerifier:
    def verify(self, bundle_path: Path) -> BundleVerificationReport:
        bundle_path = bundle_path.expanduser().resolve()
        if not bundle_path.is_file():
            raise MigrationBundleError(f"Migration bundle does not exist: {bundle_path}")
        try:
            with zipfile.ZipFile(bundle_path) as archive:
                infos = archive.infolist()
                names = [info.filename for info in infos]
                if len(names) != len(set(names)):
                    raise MigrationBundleError("Migration bundle has duplicate paths")
                for info in infos:
                    _validate_archive_entry(info)
                try:
                    manifest_bytes = archive.read(MANIFEST_PATH)
                except KeyError as error:
                    raise MigrationBundleError(
                        "Migration bundle has no manifest.json"
                    ) from error
                try:
                    manifest = MigrationBundleManifest.model_validate_json(
                        manifest_bytes
                    )
                except ValueError as error:
                    raise MigrationBundleError(
                        "Migration bundle manifest is invalid"
                    ) from error

                expected_names = {MANIFEST_PATH, *(record.path for record in manifest.files)}
                if set(names) != expected_names:
                    raise MigrationBundleError(
                        "Migration bundle contents do not match the manifest"
                    )
                file_paths = {record.path for record in manifest.files}
                if len(file_paths) != len(manifest.files):
                    raise MigrationBundleError(
                        "Migration bundle manifest has duplicate file paths"
                    )
                if any(
                    database.path not in file_paths
                    for database in manifest.databases
                ):
                    raise MigrationBundleError(
                        "Migration bundle database snapshot is not in the file inventory"
                    )
                total_bytes = 0
                for record in manifest.files:
                    size, digest = _archive_entry_digest(archive, record.path)
                    if size != record.size or digest != record.sha256:
                        raise MigrationBundleError(
                            f"Migration bundle checksum mismatch: {record.path}"
                        )
                    total_bytes += size
                if total_bytes != manifest.total_bytes:
                    raise MigrationBundleError(
                        "Migration bundle total size does not match the manifest"
                    )

                verified_tables = self._verify_database_snapshots(
                    archive,
                    manifest,
                )
        except zipfile.BadZipFile as error:
            raise MigrationBundleError("Migration bundle is not a valid ZIP file") from error

        return BundleVerificationReport(
            valid=True,
            files_verified=len(manifest.files),
            total_bytes=total_bytes,
            database_tables_verified=verified_tables,
        )

    def extract_verified(
        self,
        bundle_path: Path,
        destination: Path,
    ) -> MigrationBundleManifest:
        """Verify a bundle and materialize its declared payload safely."""
        bundle_path = bundle_path.expanduser().resolve()
        destination = destination.expanduser().resolve()
        self.verify(bundle_path)
        if destination.exists() and any(destination.iterdir()):
            raise MigrationBundleError(
                f"Bundle extraction destination is not empty: {destination}"
            )
        destination.mkdir(parents=True, exist_ok=True)

        try:
            with zipfile.ZipFile(bundle_path) as archive:
                infos = archive.infolist()
                names = [info.filename for info in infos]
                if len(names) != len(set(names)):
                    raise MigrationBundleError(
                        "Migration bundle changed while extracting"
                    )
                for info in infos:
                    _validate_archive_entry(info)
                manifest = MigrationBundleManifest.model_validate_json(
                    archive.read(MANIFEST_PATH)
                )
                expected_names = {
                    MANIFEST_PATH,
                    *(record.path for record in manifest.files),
                }
                if set(names) != expected_names:
                    raise MigrationBundleError(
                        "Migration bundle changed while extracting"
                    )
                total_bytes = 0
                for record in manifest.files:
                    target = destination.joinpath(*PurePosixPath(record.path).parts)
                    if not target.resolve().is_relative_to(destination):
                        raise MigrationBundleError(
                            f"Unsafe path in migration bundle: {record.path}"
                        )
                    target.parent.mkdir(parents=True, exist_ok=True)
                    digest = hashlib.sha256()
                    size = 0
                    with archive.open(record.path) as source, target.open("xb") as output:
                        for chunk in iter(lambda: source.read(1024 * 1024), b""):
                            size += len(chunk)
                            digest.update(chunk)
                            output.write(chunk)
                    if size != record.size or digest.hexdigest() != record.sha256:
                        raise MigrationBundleError(
                            f"Migration bundle changed while extracting: {record.path}"
                        )
                    total_bytes += size
                if total_bytes != manifest.total_bytes:
                    raise MigrationBundleError(
                        "Migration bundle changed while extracting"
                    )
                for database in manifest.databases:
                    snapshot = destination.joinpath(
                        *PurePosixPath(database.path).parts
                    )
                    if _inspect_sqlite_database(snapshot) != database.table_rows:
                        raise MigrationBundleError(
                            f"Database table counts do not match: {database.path}"
                        )
        except (KeyError, ValueError, zipfile.BadZipFile) as error:
            raise MigrationBundleError(
                "Migration bundle changed while extracting"
            ) from error
        return manifest

    @staticmethod
    def _verify_database_snapshots(
        archive: zipfile.ZipFile,
        manifest: MigrationBundleManifest,
    ) -> int:
        verified_tables = 0
        with tempfile.TemporaryDirectory(prefix="hfa-bundle-verify-") as temporary:
            temporary_root = Path(temporary)
            for database in manifest.databases:
                snapshot_path = temporary_root / Path(database.path).name
                with archive.open(database.path) as source, snapshot_path.open("wb") as target:
                    shutil.copyfileobj(source, target)
                table_rows = _inspect_sqlite_database(snapshot_path)
                if table_rows != database.table_rows:
                    raise MigrationBundleError(
                        f"Database table counts do not match: {database.path}"
                    )
                verified_tables += len(table_rows)
        return verified_tables


def _backup_sqlite_database(
    source_path: Path,
    destination_path: Path,
    *,
    role: str,
) -> DatabaseSnapshotRecord:
    source_uri = f"file:{source_path.as_posix()}?mode=ro"
    try:
        with closing(sqlite3.connect(source_uri, uri=True)) as source:
            with closing(sqlite3.connect(destination_path)) as destination:
                source.backup(destination)
                journal_mode = destination.execute(
                    "PRAGMA journal_mode = DELETE"
                ).fetchone()[0]
                if journal_mode.lower() != "delete":
                    raise MigrationBundleError(
                        f"Could not normalize SQLite snapshot: {source_path}"
                    )
    except sqlite3.Error as error:
        raise MigrationBundleError(
            f"Could not snapshot SQLite database: {source_path}"
        ) from error
    return DatabaseSnapshotRecord(
        path=destination_path.as_posix().split("/payload/", 1)[-1],
        role=role,
        table_rows=_inspect_sqlite_database(destination_path),
    )


def _inspect_sqlite_database(database_path: Path) -> dict[str, int]:
    source_uri = f"file:{database_path.resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(source_uri, uri=True)) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise MigrationBundleError(
                f"SQLite integrity check failed: {database_path.name}"
            )
        table_names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                "ORDER BY name"
            )
        ]
        return {
            table_name: connection.execute(
                f"SELECT COUNT(*) FROM {_quote_sqlite_identifier(table_name)}"
            ).fetchone()[0]
            for table_name in table_names
        }


def _quote_sqlite_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _inventory_payload(staging: Path) -> list[BundleFileRecord]:
    records: list[BundleFileRecord] = []
    for path in sorted(staging.rglob("*")):
        if not path.is_file() or path.name == MANIFEST_PATH:
            continue
        relative_path = path.relative_to(staging).as_posix()
        records.append(
            BundleFileRecord(
                path=relative_path,
                category=relative_path.split("/", 1)[0],
                size=path.stat().st_size,
                sha256=_file_digest(path),
            )
        )
    return records


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_archive(staging: Path, destination: Path) -> None:
    with zipfile.ZipFile(
        destination,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6,
    ) as archive:
        for path in sorted(staging.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(staging).as_posix())


def _validate_archive_entry(info: zipfile.ZipInfo) -> None:
    path = PurePosixPath(info.filename)
    if path.is_absolute() or ".." in path.parts or "\\" in info.filename:
        raise MigrationBundleError(f"Unsafe path in migration bundle: {info.filename}")
    file_type = stat.S_IFMT(info.external_attr >> 16)
    if file_type == stat.S_IFLNK:
        raise MigrationBundleError(
            f"Symbolic links are not allowed in migration bundles: {info.filename}"
        )


def _archive_entry_digest(
    archive: zipfile.ZipFile,
    path: str,
) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with archive.open(path) as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()
