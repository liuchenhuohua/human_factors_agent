from pathlib import Path

from app.adapters.problem_framer import RuleBasedProblemFramer
from app.adapters.sqlite_project_store import SQLiteProjectStore
from app.domain.project import ProjectIntake
from app.domain.workspace import ProjectWorkspaceSnapshot
from app.workflows.project_cleanup import ProjectResourceCleaner
from app.workflows.project_workflow import ProjectWorkflow


class Recorder:
    def __init__(self, fail_on: str | None = None) -> None:
        self.deleted: list[str] = []
        self._fail_on = fail_on

    def delete(self, key: str) -> None:
        if key == self._fail_on:
            raise OSError("boom")
        self.deleted.append(key)

    def delete_thread(self, thread_id: str) -> None:
        self.deleted.append(thread_id)


def test_cleaner_removes_checkpoints_and_reports_file_failures(tmp_path: Path) -> None:
    workflow = ProjectWorkflow(
        RuleBasedProblemFramer(), SQLiteProjectStore(tmp_path / "cleanup.db")
    )
    project = workflow.start(
        ProjectIntake(
            name="清理测试",
            pain_point="复杂界面导致操作员认知负荷升高且容易出错",
            population="控制室操作员",
            context="日常监控与告警处置任务",
        )
    )
    snapshot = ProjectWorkspaceSnapshot(
        project=project,
        evidence=None,
        experiment_plan=None,
        preparation=None,
        datasets=None,
        analysis=None,
        recommendation_report=None,
        retrieved_at=project.updated_at,
    )
    checkpoints = Recorder()
    cleaner = ProjectResourceCleaner(Recorder(), Recorder(), checkpoints)

    assert cleaner.clean(snapshot) == []
    assert checkpoints.deleted == [str(project.id), f"evidence:{project.id}"]

    class Broken(Recorder):
        def delete_thread(self, thread_id: str) -> None:
            raise OSError("db locked")

    failures = ProjectResourceCleaner(Recorder(), Recorder(), Broken()).clean(snapshot)
    assert len(failures) == 2
