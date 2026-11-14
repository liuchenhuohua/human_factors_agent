import hashlib
import json
from uuid import UUID

from app.domain.analysis import AnalysisResult, AnalysisStatus
from app.domain.evidence import EvidenceSynthesis, EvidenceSynthesisContent, ReviewStatus
from app.domain.evidence_ports import EvidenceStore
from app.domain.experiment import ExperimentPlan, ExperimentPlanContent, ExperimentStatus
from app.domain.experiment_ports import ExperimentStore
from app.domain.project import GenerationMetadata
from app.domain.recommendation import (
    ConclusionDirection,
    RecommendationReport,
    RecommendationReportContent,
    RecommendationReportReviewRequest,
    RecommendationStatus,
)
from app.domain.recommendation_ports import RecommendationGenerator, RecommendationStore
from app.workflows.analysis_workflow import AnalysisWorkflow


class RecommendationWorkflow:
    """Own traceable human-factors conclusions and implementation advice."""

    def __init__(
        self,
        generator: RecommendationGenerator,
        store: RecommendationStore,
        evidence_store: EvidenceStore,
        experiment_store: ExperimentStore,
        analysis_workflow: AnalysisWorkflow,
    ) -> None:
        self._generator = generator
        self._store = store
        self._evidence_store = evidence_store
        self._experiment_store = experiment_store
        self._analysis_workflow = analysis_workflow

    def generate(self, project_id: UUID) -> RecommendationReport:
        synthesis, experiment, result = self._dependencies(project_id)
        content = self._generator.generate(synthesis, experiment, result)
        content = content.model_copy(
            update={
                "conclusions": [
                    conclusion.model_copy(
                        update={
                            "analysis_result_id": result.id,
                            "statistical_basis": self._canonical_statistical_basis(result),
                        }
                    )
                    for conclusion in content.conclusions
                ]
            }
        )
        self._validate_content(content, synthesis, result)
        report = RecommendationReport(
            **content.model_dump(),
            project_id=project_id,
            source_synthesis_id=synthesis.id,
            source_synthesis_hash=self._synthesis_hash(synthesis),
            source_experiment_id=experiment.id,
            source_experiment_hash=self._experiment_hash(experiment),
            source_analysis_result_id=result.id,
            source_analysis_result_hash=self._result_hash(result),
            generation=GenerationMetadata(
                generator=self._generator.generator_name,
                model=self._generator.model,
                prompt_version=self._generator.prompt_version,
            ),
        )
        self._store.save(report)
        return report

    def review(
        self,
        project_id: UUID,
        request: RecommendationReportReviewRequest,
    ) -> RecommendationReport:
        synthesis, experiment, result = self._dependencies(project_id)
        report = self._require_report(project_id)
        self._require_current_sources(report, synthesis, experiment, result)
        self._validate_content(request.content, synthesis, result)
        report = report.review(request)
        self._store.save(report)
        return report

    def get(self, project_id: UUID) -> RecommendationReport | None:
        report = self._store.get(project_id)
        if report is None:
            return None
        try:
            synthesis, experiment, result = self._dependencies(project_id)
            self._require_current_sources(report, synthesis, experiment, result)
            current = True
        except (KeyError, ValueError):
            current = False
        if not current and report.status is not RecommendationStatus.STALE:
            report = report.mark_stale()
            self._store.save(report)
        return report

    def _dependencies(
        self,
        project_id: UUID,
    ) -> tuple[EvidenceSynthesis, ExperimentPlan, AnalysisResult]:
        review = self._evidence_store.get_by_project(project_id)
        if review is None or review.synthesis is None:
            raise KeyError("Evidence synthesis not found")
        synthesis = review.synthesis
        if synthesis.status is not ReviewStatus.APPROVED:
            raise ValueError("Evidence synthesis must be approved")
        experiment = self._experiment_store.get_by_project(project_id)
        if experiment is None:
            raise KeyError("Experiment plan not found")
        if experiment.status is not ExperimentStatus.APPROVED:
            raise ValueError("Experiment plan must be approved")
        workspace = self._analysis_workflow.get(project_id)
        if workspace is None or workspace.result is None:
            raise KeyError("Analysis result not found")
        result = workspace.result
        if result.status is not AnalysisStatus.APPROVED:
            raise ValueError("Analysis result must be approved")
        return synthesis, experiment, result

    @staticmethod
    def _validate_content(
        content: RecommendationReportContent,
        synthesis: EvidenceSynthesis,
        result: AnalysisResult,
    ) -> None:
        allowed_evidence = {row.evidence_item_id for row in synthesis.matrix}
        for conclusion in content.conclusions:
            if not set(conclusion.evidence_item_ids).issubset(allowed_evidence):
                raise ValueError("Conclusion references evidence outside the approved matrix")
            if conclusion.analysis_result_id != result.id:
                raise ValueError("Conclusion references a different analysis result")
            if conclusion.statistical_basis != RecommendationWorkflow._canonical_statistical_basis(result):
                raise ValueError("Conclusion statistical basis must match the approved result")
            if (
                conclusion.direction is ConclusionDirection.SUPPORTED
                and not result.test_result.significant
            ):
                raise ValueError(
                    "A non-significant result cannot support a positive conclusion"
                )
        for recommendation in content.recommendations:
            if not set(recommendation.evidence_item_ids).issubset(allowed_evidence):
                raise ValueError(
                    "Recommendation references evidence outside the approved matrix"
                )
            if recommendation.analysis_result_id != result.id:
                raise ValueError("Recommendation references a different analysis result")

    def _require_report(self, project_id: UUID) -> RecommendationReport:
        report = self._store.get(project_id)
        if report is None:
            raise KeyError(f"Recommendation report for project {project_id} not found")
        return report

    def _require_current_sources(
        self,
        report: RecommendationReport,
        synthesis: EvidenceSynthesis,
        experiment: ExperimentPlan,
        result: AnalysisResult,
    ) -> None:
        if (
            report.source_synthesis_id != synthesis.id
            or report.source_synthesis_hash != self._synthesis_hash(synthesis)
            or report.source_experiment_id != experiment.id
            or report.source_experiment_hash != self._experiment_hash(experiment)
            or report.source_analysis_result_id != result.id
            or report.source_analysis_result_hash != self._result_hash(result)
        ):
            raise ValueError("Recommendation sources changed; generate a new report")

    @staticmethod
    def _hash_payload(payload: object) -> str:
        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def _synthesis_hash(cls, synthesis: EvidenceSynthesis) -> str:
        content = EvidenceSynthesisContent.model_validate(
            synthesis.model_dump(include=set(EvidenceSynthesisContent.model_fields))
        )
        return cls._hash_payload(content.model_dump(mode="json"))

    @classmethod
    def _experiment_hash(cls, experiment: ExperimentPlan) -> str:
        content = ExperimentPlanContent.model_validate(
            experiment.model_dump(include=set(ExperimentPlanContent.model_fields))
        )
        return cls._hash_payload(content.model_dump(mode="json"))

    @classmethod
    def _result_hash(cls, result: AnalysisResult) -> str:
        payload = result.model_dump(
            mode="json",
            exclude={
                "status",
                "reviewer_note",
                "reviewed_at",
                "created_at",
                "updated_at",
            },
        )
        return cls._hash_payload(payload)

    @staticmethod
    def _canonical_statistical_basis(result: AnalysisResult) -> str:
        test = result.test_result
        interval = (
            f"，{int((test.confidence_level or 0.95) * 100)}% CI "
            f"[{test.confidence_interval[0]:.3g}, {test.confidence_interval[1]:.3g}]"
            if test.confidence_interval
            else ""
        )
        return (
            f"{test.test_name}：{test.statistic_name}={test.statistic:.3g}，"
            f"p={test.p_value:.4g}，{test.effect_size_name}={test.effect_size:.3g}"
            f"{interval}；分析了 {result.observations_analyzed} 个参与者级观测。"
        )
