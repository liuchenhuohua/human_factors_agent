import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.domain.jobs import BackgroundJob
from app.domain.project import utc_now


_MIGRATION_RESULT = re.compile(
    r"human-factors-migration-"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"-attempt-[1-9][0-9]*\.zip"
)


@dataclass(frozen=True)
class MigrationResultCleanupReport:
    scanned_files: int = 0
    deleted_files: int = 0
    retained_files: int = 0
    failures: list[str] = field(default_factory=list)


class MigrationResultCleaner:
    """Apply conservative retention rules to server-owned migration ZIP files."""

    def __init__(
        self,
        export_root: Path,
        *,
        orphan_grace: timedelta = timedelta(hours=1),
        result_retention: timedelta = timedelta(days=30),
    ) -> None:
        if orphan_grace.total_seconds() < 0:
            raise ValueError("Migration orphan grace must not be negative")
        if result_retention.total_seconds() <= 0:
            raise ValueError("Migration result retention must be positive")
        self._export_root = export_root.expanduser().resolve()
        self._orphan_grace = orphan_grace
        self._result_retention = result_retention

    def run(
        self,
        jobs: list[BackgroundJob],
        *,
        now: datetime | None = None,
    ) -> MigrationResultCleanupReport:
        if not self._export_root.is_dir():
            return MigrationResultCleanupReport()
        current_time = (now or utc_now()).astimezone(timezone.utc)
        protected, expired = self._classify_job_results(jobs, current_time)
        orphan_cutoff = current_time - self._orphan_grace
        scanned = 0
        deleted = 0
        retained = 0
        failures: list[str] = []
        try:
            entries = list(self._export_root.iterdir())
        except OSError as error:
            return MigrationResultCleanupReport(failures=[str(error)])
        for path in entries:
            if not _MIGRATION_RESULT.fullmatch(path.name) or path.is_symlink():
                continue
            try:
                if not path.is_file():
                    continue
                modified_at = datetime.fromtimestamp(
                    path.stat().st_mtime,
                    tz=timezone.utc,
                )
            except OSError as error:
                failures.append(f"{path.name}: {error}")
                continue
            scanned += 1
            should_delete = path.name in expired or (
                path.name not in protected and modified_at <= orphan_cutoff
            )
            if not should_delete:
                retained += 1
                continue
            try:
                path.unlink()
                deleted += 1
            except OSError as error:
                failures.append(f"{path.name}: {error}")
        return MigrationResultCleanupReport(
            scanned_files=scanned,
            deleted_files=deleted,
            retained_files=retained,
            failures=failures,
        )

    def _classify_job_results(
        self,
        jobs: list[BackgroundJob],
        now: datetime,
    ) -> tuple[set[str], set[str]]:
        protected: set[str] = set()
        expired: set[str] = set()
        retention_cutoff = now - self._result_retention
        for job in jobs:
            if job.kind != "migration_bundle":
                continue
            if job.status == "running" and job.attempt > 0:
                protected.add(_attempt_filename(job))
            if job.status != "succeeded" or job.result is None:
                continue
            filename = job.result.get("filename")
            if not isinstance(filename, str) or not _MIGRATION_RESULT.fullmatch(filename):
                continue
            finished_at = (
                job.finished_at.astimezone(timezone.utc)
                if job.finished_at is not None
                else None
            )
            if finished_at is not None and finished_at < retention_cutoff:
                expired.add(filename)
            else:
                protected.add(filename)
        return protected, expired


def _attempt_filename(job: BackgroundJob) -> str:
    return f"human-factors-migration-{job.id}-attempt-{job.attempt}.zip"
