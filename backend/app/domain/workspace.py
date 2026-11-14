from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.analysis import AnalysisWorkspace
from app.domain.dataset import DatasetRegistry
from app.domain.evidence import EvidenceReview
from app.domain.experiment import ExperimentPlan
from app.domain.preparation import StudyPreparation
from app.domain.project import Project
from app.domain.recommendation import RecommendationReport


class ProjectSummary(BaseModel):
    id: UUID
    name: str
    stage: str
    current_step: str
    completion_percent: int = Field(ge=0, le=100)
    final_report_status: str | None = None
    updated_at: datetime


class ProjectWorkspaceSnapshot(BaseModel):
    project: Project
    evidence: EvidenceReview | None = None
    experiment_plan: ExperimentPlan | None = None
    preparation: StudyPreparation | None = None
    datasets: DatasetRegistry | None = None
    analysis: AnalysisWorkspace | None = None
    recommendation_report: RecommendationReport | None = None
    retrieved_at: datetime
