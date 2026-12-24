from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from app.database_schema import (
    analysis_workspaces,
    dataset_registries,
    evidence_reviews,
    experiment_plans,
    project_owners,
    projects,
    recommendation_reports,
    study_preparations,
)

_PROJECT_ID_TABLES = (
    recommendation_reports,
    analysis_workspaces,
    dataset_registries,
    study_preparations,
    experiment_plans,
    evidence_reviews,
    project_owners,
)


class SqlProjectPurger:
    """Remove every database record of one project in a single transaction."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def purge(self, project_id: UUID) -> None:
        key = str(project_id)
        with self._engine.begin() as connection:
            for table in _PROJECT_ID_TABLES:
                connection.execute(sa.delete(table).where(table.c.project_id == key))
            connection.execute(sa.delete(projects).where(projects.c.id == key))
