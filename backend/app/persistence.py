from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.pool import NullPool

from app.adapters.postgres_stores import (
    PostgresAnalysisStore,
    PostgresDatasetStore,
    PostgresEvidenceStore,
    PostgresExperimentStore,
    PostgresIdentityStore,
    PostgresPreparationStore,
    PostgresProjectStore,
    PostgresRecommendationStore,
)
from app.adapters.background_job_stores import (
    SQLiteBackgroundJobStore,
    SqlAlchemyBackgroundJobStore,
)
from app.adapters.project_purger import SqlProjectPurger
from app.adapters.project_write_lock import (
    InProcessProjectWriteLock,
    PostgresProjectWriteLock,
)
from app.adapters.sqlite_analysis_store import SQLiteAnalysisStore
from app.adapters.sqlite_dataset_store import SQLiteDatasetStore
from app.adapters.sqlite_evidence_store import SQLiteEvidenceStore
from app.adapters.sqlite_experiment_store import SQLiteExperimentStore
from app.adapters.sqlite_identity_store import SQLiteIdentityStore
from app.adapters.sqlite_preparation_store import SQLitePreparationStore
from app.adapters.sqlite_project_store import SQLiteProjectStore
from app.adapters.sqlite_recommendation_store import SQLiteRecommendationStore
from app.config import Settings
from app.database_migrations import (
    DatabaseMigrationManager,
    normalize_sqlalchemy_database_url,
    sqlite_database_url,
)
from app.domain.concurrency import ProjectWriteLock
from app.domain.dataset_ports import DatasetStore
from app.domain.evidence_ports import EvidenceStore
from app.domain.experiment_ports import ExperimentStore
from app.domain.identity_ports import IdentityStore
from app.domain.job_ports import BackgroundJobStore
from app.domain.ports import ProjectStore
from app.domain.preparation_ports import PreparationStore
from app.domain.recommendation_ports import RecommendationStore
from app.workflows.analysis_workflow import AnalysisStore


class PersistenceConfigurationError(ValueError):
    pass


@dataclass
class PersistenceBundle:
    backend: Literal["sqlite", "postgresql"]
    project_store: ProjectStore
    evidence_store: EvidenceStore
    experiment_store: ExperimentStore
    preparation_store: PreparationStore
    dataset_store: DatasetStore
    analysis_store: AnalysisStore
    recommendation_store: RecommendationStore
    identity_store: IdentityStore
    background_job_store: BackgroundJobStore
    project_write_lock: ProjectWriteLock
    project_purger: SqlProjectPurger
    _engine: Engine | None = field(default=None, repr=False)
    _lock_engine: Engine | None = field(default=None, repr=False)

    def close(self) -> None:
        if self._lock_engine is not None:
            self._lock_engine.dispose()
        if self._engine is not None:
            self._engine.dispose()


def build_persistence(app_settings: Settings) -> PersistenceBundle:
    if app_settings.database_url is None:
        database_path = app_settings.database_path
        return PersistenceBundle(
            backend="sqlite",
            project_store=SQLiteProjectStore(database_path),
            evidence_store=SQLiteEvidenceStore(database_path),
            experiment_store=SQLiteExperimentStore(database_path),
            preparation_store=SQLitePreparationStore(database_path),
            dataset_store=SQLiteDatasetStore(database_path),
            analysis_store=SQLiteAnalysisStore(database_path),
            recommendation_store=SQLiteRecommendationStore(database_path),
            identity_store=SQLiteIdentityStore(database_path),
            background_job_store=SQLiteBackgroundJobStore(database_path),
            project_write_lock=InProcessProjectWriteLock(),
            project_purger=SqlProjectPurger(
                create_engine(sqlite_database_url(database_path), poolclass=NullPool)
            ),
        )

    raw_database_url = app_settings.database_url.get_secret_value()
    database_url = normalize_sqlalchemy_database_url(raw_database_url)
    if make_url(database_url).get_backend_name() != "postgresql":
        raise PersistenceConfigurationError(
            "HFA_DATABASE_URL currently supports only PostgreSQL URLs"
        )

    DatabaseMigrationManager(database_url).upgrade()
    engine = create_engine(database_url, pool_pre_ping=True)
    lock_engine = create_engine(database_url, poolclass=NullPool)
    return PersistenceBundle(
        backend="postgresql",
        project_store=PostgresProjectStore(engine),
        evidence_store=PostgresEvidenceStore(engine),
        experiment_store=PostgresExperimentStore(engine),
        preparation_store=PostgresPreparationStore(engine),
        dataset_store=PostgresDatasetStore(engine),
        analysis_store=PostgresAnalysisStore(engine),
        recommendation_store=PostgresRecommendationStore(engine),
        identity_store=PostgresIdentityStore(engine),
        background_job_store=SqlAlchemyBackgroundJobStore(engine),
        project_write_lock=PostgresProjectWriteLock(lock_engine),
        project_purger=SqlProjectPurger(engine),
        _engine=engine,
        _lock_engine=lock_engine,
    )
