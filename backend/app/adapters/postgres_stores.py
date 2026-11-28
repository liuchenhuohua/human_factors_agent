from datetime import datetime
from typing import Generic, TypeVar
from uuid import UUID, uuid4

from pydantic import BaseModel
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from app.database_schema import (
    analysis_workspaces,
    auth_sessions,
    dataset_registries,
    evidence_reviews,
    experiment_plans,
    project_owners,
    projects,
    recommendation_reports,
    study_preparations,
    user_accounts,
)
from app.domain.analysis import AnalysisWorkspace
from app.domain.dataset import DatasetRegistry
from app.domain.evidence import EvidenceReview
from app.domain.experiment import ExperimentPlan
from app.domain.identity import StoredIdentity, StoredSession, UserAccount
from app.domain.preparation import StudyPreparation
from app.domain.project import Project, utc_now
from app.domain.recommendation import RecommendationReport


ModelT = TypeVar("ModelT", bound=BaseModel)


class _JsonDocumentStore(Generic[ModelT]):
    def __init__(
        self,
        engine: Engine,
        table: sa.Table,
        key_column: str,
        model_type: type[ModelT],
    ) -> None:
        self._engine = engine
        self._table = table
        self._key_column = key_column
        self._model_type = model_type

    def save(self, key: UUID, model: ModelT, updated_at: datetime) -> None:
        values = {
            self._key_column: str(key),
            "payload": model.model_dump_json(),
            "updated_at": updated_at.isoformat(),
        }
        with self._engine.begin() as connection:
            _upsert(connection, self._table, [self._key_column], values)

    def get(self, key: UUID) -> ModelT | None:
        query = sa.select(self._table.c.payload).where(
            self._table.c[self._key_column] == str(key)
        )
        with self._engine.connect() as connection:
            payload = connection.execute(query).scalar_one_or_none()
        return self._model_type.model_validate_json(payload) if payload else None

    def list(self) -> list[ModelT]:
        query = sa.select(self._table.c.payload).order_by(
            self._table.c.updated_at.desc()
        )
        with self._engine.connect() as connection:
            payloads = connection.execute(query).scalars().all()
        return [self._model_type.model_validate_json(payload) for payload in payloads]


class PostgresProjectStore:
    def __init__(self, engine: Engine) -> None:
        self._documents = _JsonDocumentStore(engine, projects, "id", Project)

    def save(self, project: Project) -> None:
        self._documents.save(project.id, project, project.updated_at)

    def get(self, project_id: UUID) -> Project | None:
        return self._documents.get(project_id)

    def list(self) -> list[Project]:
        return self._documents.list()


class PostgresEvidenceStore:
    def __init__(self, engine: Engine) -> None:
        self._documents = _JsonDocumentStore(
            engine, evidence_reviews, "project_id", EvidenceReview
        )

    def save(self, review: EvidenceReview) -> None:
        self._documents.save(review.project_id, review, review.updated_at)

    def get_by_project(self, project_id: UUID) -> EvidenceReview | None:
        return self._documents.get(project_id)


class PostgresExperimentStore:
    def __init__(self, engine: Engine) -> None:
        self._documents = _JsonDocumentStore(
            engine, experiment_plans, "project_id", ExperimentPlan
        )

    def save(self, plan: ExperimentPlan) -> None:
        self._documents.save(plan.project_id, plan, plan.updated_at)

    def get_by_project(self, project_id: UUID) -> ExperimentPlan | None:
        return self._documents.get(project_id)


class PostgresPreparationStore:
    def __init__(self, engine: Engine) -> None:
        self._documents = _JsonDocumentStore(
            engine, study_preparations, "project_id", StudyPreparation
        )

    def save(self, preparation: StudyPreparation) -> None:
        self._documents.save(
            preparation.project_id, preparation, preparation.updated_at
        )

    def get(self, project_id: UUID) -> StudyPreparation | None:
        return self._documents.get(project_id)


class PostgresDatasetStore:
    def __init__(self, engine: Engine) -> None:
        self._documents = _JsonDocumentStore(
            engine, dataset_registries, "project_id", DatasetRegistry
        )

    def save(self, registry: DatasetRegistry) -> None:
        self._documents.save(registry.project_id, registry, registry.updated_at)

    def get(self, project_id: UUID) -> DatasetRegistry | None:
        return self._documents.get(project_id)


class PostgresAnalysisStore:
    def __init__(self, engine: Engine) -> None:
        self._documents = _JsonDocumentStore(
            engine, analysis_workspaces, "project_id", AnalysisWorkspace
        )

    def save(self, workspace: AnalysisWorkspace) -> None:
        self._documents.save(workspace.project_id, workspace, workspace.updated_at)

    def get(self, project_id: UUID) -> AnalysisWorkspace | None:
        return self._documents.get(project_id)


class PostgresRecommendationStore:
    def __init__(self, engine: Engine) -> None:
        self._documents = _JsonDocumentStore(
            engine, recommendation_reports, "project_id", RecommendationReport
        )

    def save(self, report: RecommendationReport) -> None:
        self._documents.save(report.project_id, report, report.updated_at)

    def get(self, project_id: UUID) -> RecommendationReport | None:
        return self._documents.get(project_id)


class PostgresIdentityStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def create_account(self, email: str, password_digest: str) -> StoredIdentity:
        try:
            with self._engine.begin() as connection:
                if connection.dialect.name == "postgresql":
                    connection.exec_driver_sql(
                        "LOCK TABLE user_accounts IN EXCLUSIVE MODE"
                    )
                is_admin = (
                    connection.execute(
                        sa.select(sa.func.count()).select_from(user_accounts)
                    ).scalar_one()
                    == 0
                )
                identity = StoredIdentity(
                    id=uuid4(),
                    email=email,
                    password_digest=password_digest,
                    is_admin=is_admin,
                )
                connection.execute(
                    sa.insert(user_accounts).values(
                        id=str(identity.id),
                        email=identity.email,
                        password_digest=identity.password_digest,
                        is_admin=int(identity.is_admin),
                        created_at=identity.created_at.isoformat(),
                    )
                )
        except IntegrityError as error:
            raise ValueError("An account with this email already exists") from error
        return identity

    def find_by_email(self, email: str) -> StoredIdentity | None:
        query = sa.select(user_accounts).where(user_accounts.c.email == email)
        with self._engine.connect() as connection:
            row = connection.execute(query).mappings().one_or_none()
        return self._stored_identity(row) if row else None

    def get_account(self, user_id: UUID) -> UserAccount | None:
        query = sa.select(user_accounts).where(user_accounts.c.id == str(user_id))
        with self._engine.connect() as connection:
            row = connection.execute(query).mappings().one_or_none()
        return self._user_account(row) if row else None

    def replace_password_and_delete_sessions(
        self,
        user_id: UUID,
        password_digest: str,
    ) -> None:
        with self._engine.begin() as connection:
            connection.execute(
                sa.update(user_accounts)
                .where(user_accounts.c.id == str(user_id))
                .values(password_digest=password_digest)
            )
            connection.execute(
                sa.delete(auth_sessions).where(
                    auth_sessions.c.user_id == str(user_id)
                )
            )

    def save_session(
        self,
        token_digest: str,
        user_id: UUID,
        expires_at: datetime,
    ) -> None:
        with self._engine.begin() as connection:
            connection.execute(
                sa.insert(auth_sessions).values(
                    token_digest=token_digest,
                    user_id=str(user_id),
                    expires_at=expires_at.isoformat(),
                    created_at=utc_now().isoformat(),
                )
            )

    def get_session(self, token_digest: str) -> StoredSession | None:
        query = sa.select(
            auth_sessions.c.token_digest,
            auth_sessions.c.user_id,
            auth_sessions.c.expires_at,
        ).where(auth_sessions.c.token_digest == token_digest)
        with self._engine.connect() as connection:
            row = connection.execute(query).mappings().one_or_none()
        if row is None:
            return None
        return StoredSession(
            token_digest=row["token_digest"],
            user_id=UUID(row["user_id"]),
            expires_at=datetime.fromisoformat(row["expires_at"]),
        )

    def delete_session(self, token_digest: str) -> None:
        with self._engine.begin() as connection:
            connection.execute(
                sa.delete(auth_sessions).where(
                    auth_sessions.c.token_digest == token_digest
                )
            )

    def assign_project(self, project_id: UUID, user_id: UUID) -> None:
        with self._engine.begin() as connection:
            owner_id = connection.execute(
                sa.select(project_owners.c.user_id).where(
                    project_owners.c.project_id == str(project_id)
                )
            ).scalar_one_or_none()
            if owner_id is not None and owner_id != str(user_id):
                raise PermissionError("Project is already owned by another account")
            result = _insert_do_nothing(
                connection,
                project_owners,
                ["project_id"],
                {
                    "project_id": str(project_id),
                    "user_id": str(user_id),
                    "claimed_at": utc_now().isoformat(),
                },
            )
            if result.rowcount == 0:
                current_owner = connection.execute(
                    sa.select(project_owners.c.user_id).where(
                        project_owners.c.project_id == str(project_id)
                    )
                ).scalar_one()
                if current_owner != str(user_id):
                    raise PermissionError("Project is already owned by another account")

    def claim_project_if_unowned(self, project_id: UUID, user_id: UUID) -> bool:
        with self._engine.begin() as connection:
            _insert_do_nothing(
                connection,
                project_owners,
                ["project_id"],
                {
                    "project_id": str(project_id),
                    "user_id": str(user_id),
                    "claimed_at": utc_now().isoformat(),
                },
            )
            current_owner = connection.execute(
                sa.select(project_owners.c.user_id).where(
                    project_owners.c.project_id == str(project_id)
                )
            ).scalar_one_or_none()
        return current_owner == str(user_id)

    def project_ids(self, user_id: UUID) -> set[UUID]:
        query = sa.select(project_owners.c.project_id).where(
            project_owners.c.user_id == str(user_id)
        )
        with self._engine.connect() as connection:
            project_ids = connection.execute(query).scalars().all()
        return {UUID(project_id) for project_id in project_ids}

    @staticmethod
    def _user_account(row) -> UserAccount:
        return UserAccount(
            id=UUID(row["id"]),
            email=row["email"],
            is_admin=bool(row["is_admin"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    @classmethod
    def _stored_identity(cls, row) -> StoredIdentity:
        account = cls._user_account(row)
        return StoredIdentity(
            **account.model_dump(),
            password_digest=row["password_digest"],
        )


def _upsert(
    connection: Connection,
    table: sa.Table,
    key_columns: list[str],
    values: dict[str, object],
) -> None:
    if connection.dialect.name == "postgresql":
        statement = postgresql_insert(table).values(**values)
    elif connection.dialect.name == "sqlite":
        statement = sqlite_insert(table).values(**values)
    else:
        raise RuntimeError(f"Unsupported database dialect: {connection.dialect.name}")
    update_values = {
        key: getattr(statement.excluded, key)
        for key in values
        if key not in key_columns
    }
    connection.execute(
        statement.on_conflict_do_update(
            index_elements=key_columns,
            set_=update_values,
        )
    )


def _insert_do_nothing(
    connection: Connection,
    table: sa.Table,
    key_columns: list[str],
    values: dict[str, object],
):
    if connection.dialect.name == "postgresql":
        statement = postgresql_insert(table).values(**values)
    elif connection.dialect.name == "sqlite":
        statement = sqlite_insert(table).values(**values)
    else:
        raise RuntimeError(f"Unsupported database dialect: {connection.dialect.name}")
    return connection.execute(
        statement.on_conflict_do_nothing(index_elements=key_columns)
    )
