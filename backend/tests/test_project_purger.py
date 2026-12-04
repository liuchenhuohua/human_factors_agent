from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.adapters.problem_framer import RuleBasedProblemFramer
from app.adapters.project_purger import SqlProjectPurger
from app.adapters.sqlite_identity_store import SQLiteIdentityStore
from app.adapters.sqlite_project_store import SQLiteProjectStore
from app.database_migrations import sqlite_database_url
from app.domain.project import ProjectIntake
from app.workflows.identity_workflow import IdentityWorkflow
from app.workflows.project_workflow import ProjectWorkflow


def test_purge_removes_project_and_ownership_only_for_that_project(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "purge.db"
    store = SQLiteProjectStore(database_path)
    identity_store = SQLiteIdentityStore(database_path)
    workflow = ProjectWorkflow(RuleBasedProblemFramer(), store)
    account = identity_store.create_account("owner@example.com", "digest")

    def intake(name: str) -> ProjectIntake:
        return ProjectIntake(
            name=name,
            pain_point="复杂界面导致操作员认知负荷升高且容易出错",
            population="控制室操作员",
            context="日常监控与告警处置任务",
        )

    doomed = workflow.start(intake("待删除项目"))
    kept = workflow.start(intake("保留项目"))
    identity_store.assign_project(doomed.id, account.id)
    identity_store.assign_project(kept.id, account.id)

    purger = SqlProjectPurger(
        create_engine(sqlite_database_url(database_path), poolclass=NullPool)
    )
    purger.purge(doomed.id)

    assert store.get(doomed.id) is None
    assert store.get(kept.id) is not None
    assert identity_store.project_ids(account.id) == {kept.id}
