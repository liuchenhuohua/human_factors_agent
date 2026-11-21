from pathlib import Path
from uuid import UUID

from app.background_jobs import BackgroundJobManager, JobContext, JobNotFoundError
from app.domain.identity import UserAccount
from app.domain.jobs import BackgroundJob, JobResultValue
from app.migration_bundle import MigrationBundleBuilder
from app.object_storage import ObjectStorage


class JobResultNotReadyError(RuntimeError):
    pass


class JobResultUnavailableError(RuntimeError):
    pass


class MigrationJobUnavailableError(RuntimeError):
    pass


class MigrationJobWorkflow:
    def __init__(
        self,
        jobs: BackgroundJobManager,
        *,
        domain_database_path: Path | None,
        checkpoint_database_path: Path,
        document_storage: ObjectStorage,
        dataset_storage: ObjectStorage,
        export_root: Path,
    ) -> None:
        self._jobs = jobs
        self._domain_database_path = domain_database_path
        self._checkpoint_database_path = checkpoint_database_path
        self._document_storage = document_storage
        self._dataset_storage = dataset_storage
        self._export_root = export_root.expanduser().resolve()

    def start(self, user: UserAccount) -> BackgroundJob:
        self._require_admin(user)
        if self._domain_database_path is None:
            raise MigrationJobUnavailableError(
                "Migration bundle creation currently requires SQLite domain storage"
            )
        return self._jobs.submit(
            "migration_bundle",
            user.id,
            self._create_bundle,
        )

    def get(self, job_id: UUID, user: UserAccount) -> BackgroundJob:
        job = self._jobs.get(job_id)
        if job.owner_id != user.id and not user.is_admin:
            raise JobNotFoundError(f"Background job does not exist: {job_id}")
        return job

    def list(self, user: UserAccount) -> list[BackgroundJob]:
        return self._jobs.list(None if user.is_admin else user.id)

    def result_path(self, job_id: UUID, user: UserAccount) -> Path:
        job = self.get(job_id, user)
        if job.status != "succeeded":
            raise JobResultNotReadyError("Background job has not completed successfully")
        output_path = self._output_path(job_id)
        if not output_path.is_file():
            raise JobResultUnavailableError("Background job result is no longer available")
        return output_path

    def _create_bundle(self, context: JobContext) -> dict[str, JobResultValue]:
        if self._domain_database_path is None:
            raise MigrationJobUnavailableError(
                "Migration bundle creation currently requires SQLite domain storage"
            )
        self._export_root.mkdir(parents=True, exist_ok=True)
        output_path = self._output_path(context.job_id)
        try:
            manifest = MigrationBundleBuilder(
                self._domain_database_path,
                self._checkpoint_database_path,
                self._document_storage,
                self._dataset_storage,
            ).build(output_path, progress=context.update)
        except Exception:
            output_path.unlink(missing_ok=True)
            raise
        return {
            "filename": output_path.name,
            "files": len(manifest.files),
            "total_bytes": manifest.total_bytes,
        }

    def _output_path(self, job_id: UUID) -> Path:
        return self._export_root / f"human-factors-migration-{job_id}.zip"

    @staticmethod
    def _require_admin(user: UserAccount) -> None:
        if not user.is_admin:
            raise PermissionError("Administrator access is required")
