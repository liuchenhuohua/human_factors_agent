import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy.engine import Engine

from app.checkpoint_data_import import (
    CheckpointDataImporter,
    CheckpointImportReport,
)
from app.domain_data_import import DomainDataImporter, DomainImportReport
from app.migration_bundle import (
    BundleFileRecord,
    MigrationBundleError,
    MigrationBundleManifest,
    MigrationBundleVerifier,
)


@dataclass(frozen=True)
class StorageRestoreReport:
    mode: str
    status: str
    source_files: int
    planned_files: int
    restored_files: int
    identical_files: int
    conflict_paths: list[str]

    @property
    def has_conflicts(self) -> bool:
        return bool(self.conflict_paths)


@dataclass(frozen=True)
class RestoreVerificationReport:
    verified: bool
    domain_table_rows: dict[str, int]
    checkpoints: int
    checkpoint_writes: int
    storage_files: int


@dataclass(frozen=True)
class MigrationBundleRestoreReport:
    mode: str
    status: str
    bundle: str
    domain: DomainImportReport
    checkpoints: CheckpointImportReport | None
    storage: StorageRestoreReport
    verification: RestoreVerificationReport | None

    @property
    def has_conflicts(self) -> bool:
        return (
            self.domain.has_conflicts
            or (self.checkpoints is not None and self.checkpoints.has_conflicts)
            or self.storage.has_conflicts
        )

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)


class BundleStorageRestorer:
    def __init__(
        self,
        payload_root: Path,
        manifest: MigrationBundleManifest,
        document_storage_path: Path,
        dataset_storage_path: Path,
    ) -> None:
        self._payload_root = payload_root.resolve()
        self._manifest = manifest
        self._roots = {
            "documents": document_storage_path.expanduser().resolve(),
            "datasets": dataset_storage_path.expanduser().resolve(),
        }

    def run(self, *, apply: bool = False) -> StorageRestoreReport:
        records = [
            record
            for record in self._manifest.files
            if record.category in self._roots
        ]
        planned: list[tuple[BundleFileRecord, Path, Path]] = []
        identical = 0
        conflicts: list[str] = []
        for record in records:
            source = self._payload_root.joinpath(*PurePosixPath(record.path).parts)
            target = self._target_for(record)
            if not target.exists():
                planned.append((record, source, target))
            elif target.is_file() and _file_digest(target) == record.sha256:
                identical += 1
            else:
                conflicts.append(record.path)

        restored = 0
        if apply and not conflicts:
            for record, source, target in planned:
                self._copy_without_overwrite(source, target, record.sha256)
                restored += 1

        status = "conflicts" if conflicts else "restored" if apply else "planned"
        return StorageRestoreReport(
            mode="apply" if apply else "dry-run",
            status=status,
            source_files=len(records),
            planned_files=len(planned),
            restored_files=restored,
            identical_files=identical,
            conflict_paths=conflicts,
        )

    def _target_for(self, record: BundleFileRecord) -> Path:
        parts = PurePosixPath(record.path).parts
        root = self._roots[record.category]
        target = root.joinpath(*parts[1:])
        if not target.resolve(strict=False).is_relative_to(root):
            raise MigrationBundleError(
                f"Storage path escapes its destination: {record.path}"
            )
        return target

    @staticmethod
    def _copy_without_overwrite(source: Path, target: Path, digest: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                prefix=".hfa-restore-",
                dir=target.parent,
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                with source.open("rb") as input_file:
                    shutil.copyfileobj(input_file, temporary)
            try:
                if os.name == "nt":
                    os.rename(temporary_path, target)
                    temporary_path = None
                else:
                    os.link(temporary_path, target)
            except OSError:
                if target.is_file() and _file_digest(target) == digest:
                    return
                if target.exists():
                    raise MigrationBundleError(
                        f"Storage target changed during restore: {target}"
                    )
                raise
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)


class MigrationBundleRestorer:
    def __init__(
        self,
        bundle_path: Path,
        target_engine: Engine,
        target_checkpointer: BaseCheckpointSaver,
        document_storage_path: Path,
        dataset_storage_path: Path,
    ) -> None:
        self._bundle_path = bundle_path.expanduser().resolve()
        self._target_engine = target_engine
        self._target_checkpointer = target_checkpointer
        self._document_storage_path = document_storage_path
        self._dataset_storage_path = dataset_storage_path

    def run(self, *, apply: bool = False) -> MigrationBundleRestoreReport:
        with tempfile.TemporaryDirectory(prefix="hfa-bundle-restore-") as temporary:
            payload_root = Path(temporary) / "payload"
            manifest = MigrationBundleVerifier().extract_verified(
                self._bundle_path,
                payload_root,
            )
            database_paths = {
                database.role: payload_root.joinpath(
                    *PurePosixPath(database.path).parts
                )
                for database in manifest.databases
            }
            domain_path = database_paths.get("domain")
            if domain_path is None:
                raise MigrationBundleError(
                    "Migration bundle has no domain database snapshot"
                )
            checkpoint_path = database_paths.get("langgraph-checkpoints")
            domain_importer = DomainDataImporter(domain_path, self._target_engine)
            checkpoint_importer = (
                CheckpointDataImporter(checkpoint_path, self._target_checkpointer)
                if checkpoint_path is not None
                else None
            )
            storage_restorer = BundleStorageRestorer(
                payload_root,
                manifest,
                self._document_storage_path,
                self._dataset_storage_path,
            )

            domain = domain_importer.run()
            checkpoints = checkpoint_importer.run() if checkpoint_importer else None
            storage = storage_restorer.run()
            has_conflicts = (
                domain.has_conflicts
                or (checkpoints is not None and checkpoints.has_conflicts)
                or storage.has_conflicts
            )
            if apply and not has_conflicts:
                domain = domain_importer.run(apply=True)
                has_conflicts = domain.has_conflicts
                if not has_conflicts and checkpoint_importer:
                    checkpoints = checkpoint_importer.run(apply=True)
                    has_conflicts = checkpoints.has_conflicts
                if not has_conflicts:
                    storage = storage_restorer.run(apply=True)
                    has_conflicts = storage.has_conflicts

            verification = None
            if apply and not has_conflicts:
                verification = self._verify_restored_data(
                    domain_importer,
                    checkpoint_importer,
                    storage_restorer,
                )

        status = "conflicts" if has_conflicts else "restored" if apply else "planned"
        return MigrationBundleRestoreReport(
            mode="apply" if apply else "dry-run",
            status=status,
            bundle=str(self._bundle_path),
            domain=domain,
            checkpoints=checkpoints,
            storage=storage,
            verification=verification,
        )

    @staticmethod
    def _verify_restored_data(
        domain_importer: DomainDataImporter,
        checkpoint_importer: CheckpointDataImporter | None,
        storage_restorer: BundleStorageRestorer,
    ) -> RestoreVerificationReport:
        domain = domain_importer.run()
        checkpoints = checkpoint_importer.run() if checkpoint_importer else None
        storage = storage_restorer.run()
        domain_verified = all(
            table.planned_inserts == 0
            and not table.conflict_fingerprints
            and table.identical_rows == table.source_rows
            for table in domain.tables
        )
        checkpoints_verified = checkpoints is None or (
            checkpoints.planned_checkpoints == 0
            and not checkpoints.has_conflicts
            and checkpoints.identical_checkpoints == checkpoints.source_checkpoints
        )
        storage_verified = (
            storage.planned_files == 0
            and not storage.has_conflicts
            and storage.identical_files == storage.source_files
        )
        if not (domain_verified and checkpoints_verified and storage_verified):
            raise MigrationBundleError(
                "Post-restore verification did not match the migration bundle"
            )
        return RestoreVerificationReport(
            verified=True,
            domain_table_rows={
                table.table: table.source_rows for table in domain.tables
            },
            checkpoints=(checkpoints.source_checkpoints if checkpoints else 0),
            checkpoint_writes=(checkpoints.source_writes if checkpoints else 0),
            storage_files=storage.source_files,
        )


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
