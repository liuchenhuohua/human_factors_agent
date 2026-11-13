from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.project import GenerationMetadata, utc_now


class AnalysisStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    NEEDS_REVISION = "needs_revision"
    STALE = "stale"


class AnalysisTestType(StrEnum):
    WELCH_T = "welch_t"
    PAIRED_T = "paired_t"
    ONE_WAY_ANOVA = "one_way_anova"
    PEARSON_CORRELATION = "pearson_correlation"


class AnalysisAlternative(StrEnum):
    TWO_SIDED = "two-sided"
    LESS = "less"
    GREATER = "greater"


class AnalysisAggregation(StrEnum):
    SUBJECT_CONDITION_MEAN = "subject_condition_mean"
    SUBJECT_MEAN = "subject_mean"


class MissingDataStrategy(StrEnum):
    COMPLETE_CASE = "complete_case"


class AnalysisPlanContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_type: AnalysisTestType
    outcome_field: str
    group_field: str | None = None
    subject_field: str = "participant_id"
    predictor_field: str | None = None
    group_values: list[str] = Field(default_factory=list, max_length=12)
    alpha: float = Field(gt=0, lt=1)
    alternative: AnalysisAlternative = AnalysisAlternative.TWO_SIDED
    aggregation: AnalysisAggregation
    rationale: str = Field(min_length=3, max_length=2000)
    assumptions_to_check: list[str]
    missing_data_strategy: MissingDataStrategy
    multiplicity_strategy: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def validate_test_shape(self) -> "AnalysisPlanContent":
        if self.test_type is AnalysisTestType.PEARSON_CORRELATION:
            if not self.predictor_field:
                raise ValueError("Correlation requires a predictor field")
            if self.group_field or self.group_values:
                raise ValueError("Correlation does not use group fields")
            if self.aggregation is not AnalysisAggregation.SUBJECT_MEAN:
                raise ValueError("Correlation requires subject-level mean aggregation")
        else:
            if not self.group_field:
                raise ValueError("Group comparison requires a group field")
            expected_groups = 2 if self.test_type in {
                AnalysisTestType.WELCH_T,
                AnalysisTestType.PAIRED_T,
            } else 2
            if len(self.group_values) < expected_groups:
                raise ValueError("Selected test requires at least two groups")
            if self.test_type in {
                AnalysisTestType.WELCH_T,
                AnalysisTestType.PAIRED_T,
            } and len(self.group_values) != 2:
                raise ValueError("Selected t-test requires exactly two groups")
            if self.predictor_field:
                raise ValueError("Group comparison does not use a predictor field")
            if self.aggregation is not AnalysisAggregation.SUBJECT_CONDITION_MEAN:
                raise ValueError("Group comparison requires subject-condition means")
            if (
                self.test_type is AnalysisTestType.ONE_WAY_ANOVA
                and self.alternative is not AnalysisAlternative.TWO_SIDED
            ):
                raise ValueError("One-way ANOVA does not use a one-sided alternative")
        return self


class StatisticalAnalysisPlan(AnalysisPlanContent):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    source_experiment_id: UUID
    source_experiment_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_contract_id: UUID
    source_contract_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_dataset_id: UUID
    source_dataset_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    status: AnalysisStatus = AnalysisStatus.PENDING_REVIEW
    generation: GenerationMetadata
    reviewer_note: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def review(self, request: "AnalysisPlanReviewRequest") -> "StatisticalAnalysisPlan":
        return StatisticalAnalysisPlan(
            **request.content.model_dump(),
            id=self.id,
            project_id=self.project_id,
            source_experiment_id=self.source_experiment_id,
            source_experiment_hash=self.source_experiment_hash,
            source_contract_id=self.source_contract_id,
            source_contract_hash=self.source_contract_hash,
            source_dataset_id=self.source_dataset_id,
            source_dataset_hash=self.source_dataset_hash,
            status=request.status,
            generation=GenerationMetadata(
                generator="human",
                model=None,
                prompt_version="manual-analysis-plan-review",
            ),
            reviewer_note=request.note,
            reviewed_at=utc_now(),
            created_at=self.created_at,
            updated_at=utc_now(),
        )

    def mark_stale(self) -> "StatisticalAnalysisPlan":
        if self.status is AnalysisStatus.STALE:
            return self
        return self.model_copy(
            update={"status": AnalysisStatus.STALE, "updated_at": utc_now()}
        )


class AnalysisPlanReviewRequest(BaseModel):
    content: AnalysisPlanContent
    status: AnalysisStatus
    note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_review(self) -> "AnalysisPlanReviewRequest":
        if self.status not in {AnalysisStatus.APPROVED, AnalysisStatus.NEEDS_REVISION}:
            raise ValueError("Analysis-plan review must approve or request revision")
        if self.status is AnalysisStatus.NEEDS_REVISION and not self.note:
            raise ValueError("A revision request requires a note")
        return self


class GroupDescriptive(BaseModel):
    group: str
    n: int = Field(ge=1)
    mean: float
    standard_deviation: float | None
    median: float
    minimum: float
    maximum: float


class AssumptionDiagnostic(BaseModel):
    name: str
    statistic: float | None = None
    p_value: float | None = None
    passed: bool | None = None
    interpretation: str


class StatisticalTestResult(BaseModel):
    test_name: str
    statistic_name: str
    statistic: float
    p_value: float
    degrees_of_freedom: list[float]
    estimate_name: str
    estimate: float
    confidence_level: float | None = None
    confidence_interval: list[float] | None = None
    effect_size_name: str
    effect_size: float
    significant: bool
    conclusion: str


class AnalysisResult(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    source_plan_id: UUID
    source_plan_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_dataset_id: UUID
    source_dataset_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    descriptives: list[GroupDescriptive]
    diagnostics: list[AssumptionDiagnostic]
    test_result: StatisticalTestResult
    rows_read: int = Field(ge=1)
    observations_analyzed: int = Field(ge=2)
    analysis_code_version: str
    package_versions: dict[str, str]
    status: AnalysisStatus = AnalysisStatus.PENDING_REVIEW
    reviewer_note: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def review(self, request: "AnalysisResultReviewRequest") -> "AnalysisResult":
        return self.model_copy(
            update={
                "status": request.status,
                "reviewer_note": request.note,
                "reviewed_at": utc_now(),
                "updated_at": utc_now(),
            }
        )

    def mark_stale(self) -> "AnalysisResult":
        if self.status is AnalysisStatus.STALE:
            return self
        return self.model_copy(
            update={"status": AnalysisStatus.STALE, "updated_at": utc_now()}
        )


class AnalysisResultReviewRequest(BaseModel):
    status: AnalysisStatus
    note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_review(self) -> "AnalysisResultReviewRequest":
        if self.status not in {AnalysisStatus.APPROVED, AnalysisStatus.NEEDS_REVISION}:
            raise ValueError("Analysis-result review must approve or request revision")
        if self.status is AnalysisStatus.NEEDS_REVISION and not self.note:
            raise ValueError("A revision request requires a note")
        return self


class AnalysisWorkspace(BaseModel):
    project_id: UUID
    plan: StatisticalAnalysisPlan | None = None
    result: AnalysisResult | None = None
    updated_at: datetime = Field(default_factory=utc_now)
