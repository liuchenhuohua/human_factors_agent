from datetime import datetime
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from app.domain.project import Project, ProjectStage, utc_now
from app.domain.recommendation import RecommendationStatus
from app.domain.workspace import ProjectSummary, ProjectWorkspaceSnapshot
from app.workflows.analysis_workflow import AnalysisWorkflow
from app.workflows.dataset_workflow import DatasetWorkflow
from app.workflows.evidence_workflow import EvidenceWorkflow
from app.workflows.experiment_workflow import ExperimentWorkflow
from app.workflows.preparation_workflow import PreparationWorkflow
from app.workflows.project_workflow import ProjectWorkflow
from app.workflows.recommendation_workflow import RecommendationWorkflow


class ProjectPurger(Protocol):
    def purge(self, project_id: UUID) -> None: ...


class ProjectResources(Protocol):
    def clean(self, snapshot: ProjectWorkspaceSnapshot) -> Sequence[str]: ...


class ProjectWorkspaceWorkflow:
    """Restore a complete project without exposing storage layout to callers."""

    def __init__(
        self,
        project_workflow: ProjectWorkflow,
        evidence_workflow: EvidenceWorkflow,
        experiment_workflow: ExperimentWorkflow,
        preparation_workflow: PreparationWorkflow,
        dataset_workflow: DatasetWorkflow,
        analysis_workflow: AnalysisWorkflow,
        recommendation_workflow: RecommendationWorkflow,
        project_purger: ProjectPurger | None = None,
        project_resources: ProjectResources | None = None,
    ) -> None:
        self._project_resources = project_resources
        self._project_purger = project_purger
        self._project_workflow = project_workflow
        self._evidence_workflow = evidence_workflow
        self._experiment_workflow = experiment_workflow
        self._preparation_workflow = preparation_workflow
        self._dataset_workflow = dataset_workflow
        self._analysis_workflow = analysis_workflow
        self._recommendation_workflow = recommendation_workflow

    def list(self, project_ids: set[UUID] | None = None) -> list[ProjectSummary]:
        summaries = [
            self._summary(self.get(project.id))
            for project in self._project_workflow.list()
            if project_ids is None or project.id in project_ids
        ]
        return sorted(summaries, key=lambda item: item.updated_at, reverse=True)

    def delete(self, project_id: UUID) -> Sequence[str]:
        """Delete a project; returns descriptions of files that could not be removed."""
        snapshot = self.get(project_id)
        if self._project_purger is None:
            raise RuntimeError("Project deletion is not configured")
        self._project_purger.purge(project_id)
        if self._project_resources is None:
            return []
        return self._project_resources.clean(snapshot)

    def get(self, project_id: UUID) -> ProjectWorkspaceSnapshot:
        project = self._project_workflow.get(project_id)
        if project is None:
            raise KeyError(f"Project {project_id} not found")
        return ProjectWorkspaceSnapshot(
            project=project,
            evidence=self._evidence_workflow.get(project_id),
            experiment_plan=self._experiment_workflow.get(project_id),
            preparation=self._preparation_workflow.get(project_id),
            datasets=self._dataset_workflow.get(project_id),
            analysis=self._analysis_workflow.get(project_id),
            recommendation_report=self._recommendation_workflow.get(project_id),
            retrieved_at=utc_now(),
        )

    @staticmethod
    def _summary(snapshot: ProjectWorkspaceSnapshot) -> ProjectSummary:
        project = snapshot.project
        step = "问题界定"
        completion = 5
        if project.stage is ProjectStage.PROBLEM_FRAME_APPROVED:
            completion = 15
        if snapshot.evidence is not None:
            step, completion = "文献证据", 30
        if snapshot.experiment_plan is not None:
            step, completion = "实验设计", 45
        if snapshot.preparation is not None:
            step, completion = "研究执行准备", 60
        if snapshot.datasets is not None:
            step, completion = "数据质量", 72
        if snapshot.analysis is not None:
            step, completion = "统计分析", 85
        report = snapshot.recommendation_report
        if report is not None:
            step = "人因建议"
            completion = 100 if report.status is RecommendationStatus.APPROVED else 95
        updated_candidates: list[datetime] = [project.updated_at]
        for artifact in [
            snapshot.evidence,
            snapshot.experiment_plan,
            snapshot.preparation,
            snapshot.datasets,
            snapshot.analysis,
            report,
        ]:
            if artifact is not None and hasattr(artifact, "updated_at"):
                updated_candidates.append(artifact.updated_at)
        return ProjectSummary(
            id=project.id,
            name=project.intake.name,
            stage=project.stage.value,
            current_step=step,
            completion_percent=completion,
            final_report_status=report.status.value if report is not None else None,
            updated_at=max(updated_candidates),
        )
