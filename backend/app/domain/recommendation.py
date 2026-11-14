from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.evidence import AppraisalConfidence
from app.domain.project import GenerationMetadata, utc_now


class RecommendationStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    NEEDS_REVISION = "needs_revision"
    STALE = "stale"


class ConclusionDirection(StrEnum):
    SUPPORTED = "supported"
    NOT_SUPPORTED = "not_supported"
    INCONCLUSIVE = "inconclusive"


class RecommendationPriority(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class RecommendationCategory(StrEnum):
    WORK_SYSTEM_DESIGN = "work_system_design"
    INTERFACE_DESIGN = "interface_design"
    PROCEDURE = "procedure"
    TRAINING = "training"
    ENVIRONMENT = "environment"
    MONITORING = "monitoring"
    FURTHER_RESEARCH = "further_research"


class HumanFactorsConclusion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    statement: str = Field(min_length=10, max_length=3000)
    direction: ConclusionDirection
    evidence_item_ids: list[UUID] = Field(min_length=1)
    analysis_result_id: UUID
    statistical_basis: str = Field(min_length=10, max_length=3000)
    practical_significance: str = Field(min_length=10, max_length=2000)
    confidence: AppraisalConfidence
    applicability: str = Field(min_length=10, max_length=2000)
    limitations: list[str] = Field(min_length=1, max_length=20)


class HumanFactorsRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    title: str = Field(min_length=3, max_length=300)
    action: str = Field(min_length=10, max_length=3000)
    category: RecommendationCategory
    priority: RecommendationPriority
    risk_addressed: str = Field(min_length=5, max_length=1500)
    rationale: str = Field(min_length=10, max_length=3000)
    evidence_item_ids: list[UUID] = Field(min_length=1)
    analysis_result_id: UUID
    expected_benefit: str = Field(min_length=5, max_length=1500)
    implementation_steps: list[str] = Field(min_length=1, max_length=20)
    verification_metrics: list[str] = Field(min_length=1, max_length=20)
    constraints: list[str] = Field(min_length=1, max_length=20)
    confidence: AppraisalConfidence


class RecommendationReportContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executive_summary: str = Field(min_length=20, max_length=5000)
    conclusions: list[HumanFactorsConclusion] = Field(min_length=1, max_length=12)
    recommendations: list[HumanFactorsRecommendation] = Field(
        min_length=1, max_length=20
    )
    implementation_sequence: list[UUID] = Field(min_length=1, max_length=20)
    monitoring_plan: list[str] = Field(min_length=1, max_length=20)
    report_limitations: list[str] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def validate_structure(self) -> "RecommendationReportContent":
        conclusion_ids = [item.id for item in self.conclusions]
        recommendation_ids = [item.id for item in self.recommendations]
        if len(conclusion_ids) != len(set(conclusion_ids)):
            raise ValueError("Conclusion IDs must be unique")
        if len(recommendation_ids) != len(set(recommendation_ids)):
            raise ValueError("Recommendation IDs must be unique")
        if (
            len(self.implementation_sequence) != len(set(self.implementation_sequence))
            or set(self.implementation_sequence) != set(recommendation_ids)
        ):
            raise ValueError(
                "Implementation sequence must contain every recommendation exactly once"
            )
        return self


class RecommendationReport(RecommendationReportContent):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    source_synthesis_id: UUID
    source_synthesis_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_experiment_id: UUID
    source_experiment_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_analysis_result_id: UUID
    source_analysis_result_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    status: RecommendationStatus = RecommendationStatus.PENDING_REVIEW
    generation: GenerationMetadata
    reviewer_note: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def review(self, request: "RecommendationReportReviewRequest") -> "RecommendationReport":
        return RecommendationReport(
            **request.content.model_dump(),
            id=self.id,
            project_id=self.project_id,
            source_synthesis_id=self.source_synthesis_id,
            source_synthesis_hash=self.source_synthesis_hash,
            source_experiment_id=self.source_experiment_id,
            source_experiment_hash=self.source_experiment_hash,
            source_analysis_result_id=self.source_analysis_result_id,
            source_analysis_result_hash=self.source_analysis_result_hash,
            status=request.status,
            generation=GenerationMetadata(
                generator="human",
                model=None,
                prompt_version="manual-recommendation-review",
            ),
            reviewer_note=request.note,
            reviewed_at=utc_now(),
            created_at=self.created_at,
            updated_at=utc_now(),
        )

    def mark_stale(self) -> "RecommendationReport":
        if self.status is RecommendationStatus.STALE:
            return self
        return self.model_copy(
            update={"status": RecommendationStatus.STALE, "updated_at": utc_now()}
        )


class RecommendationReportReviewRequest(BaseModel):
    content: RecommendationReportContent
    status: RecommendationStatus
    note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_review(self) -> "RecommendationReportReviewRequest":
        if self.status not in {
            RecommendationStatus.APPROVED,
            RecommendationStatus.NEEDS_REVISION,
        }:
            raise ValueError("Recommendation review must approve or request revision")
        if self.status is RecommendationStatus.NEEDS_REVISION and not self.note:
            raise ValueError("A revision request requires a note")
        return self
