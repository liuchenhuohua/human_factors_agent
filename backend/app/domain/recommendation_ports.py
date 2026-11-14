from typing import Protocol
from uuid import UUID

from app.domain.analysis import AnalysisResult
from app.domain.evidence import EvidenceSynthesis
from app.domain.experiment import ExperimentPlan
from app.domain.recommendation import RecommendationReport, RecommendationReportContent


class RecommendationGenerationError(RuntimeError):
    pass


class RecommendationGenerator(Protocol):
    generator_name: str
    model: str | None
    prompt_version: str

    def generate(
        self,
        synthesis: EvidenceSynthesis,
        experiment: ExperimentPlan,
        result: AnalysisResult,
    ) -> RecommendationReportContent: ...


class RecommendationStore(Protocol):
    def save(self, report: RecommendationReport) -> None: ...

    def get(self, project_id: UUID) -> RecommendationReport | None: ...
