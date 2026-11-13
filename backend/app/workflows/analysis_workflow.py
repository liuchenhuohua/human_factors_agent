import hashlib
import json
from typing import Protocol
from uuid import UUID

from app.adapters.scipy_analysis_engine import ScipyAnalysisEngine
from app.domain.analysis import (
    AnalysisAlternative,
    AnalysisAggregation,
    AnalysisPlanContent,
    AnalysisPlanReviewRequest,
    AnalysisResult,
    AnalysisResultReviewRequest,
    AnalysisStatus,
    AnalysisTestType,
    AnalysisWorkspace,
    StatisticalAnalysisPlan,
    MissingDataStrategy,
)
from app.domain.dataset import DatasetStatus, DatasetVersion
from app.domain.experiment import (
    ExperimentDesignType,
    ExperimentPlan,
    ExperimentPlanContent,
    ExperimentStatus,
)
from app.domain.experiment_ports import ExperimentStore
from app.domain.preparation import (
    DataContract,
    DataContractContent,
    DataFieldRole,
    DataType,
    PowerTestType,
    PowerAnalysis,
    PreparationStatus,
    TestAlternative,
)
from app.domain.project import GenerationMetadata, utc_now
from app.workflows.dataset_workflow import DatasetWorkflow
from app.workflows.preparation_workflow import PreparationWorkflow


class AnalysisStore(Protocol):
    def save(self, workspace: AnalysisWorkspace) -> None: ...

    def get(self, project_id: UUID) -> AnalysisWorkspace | None: ...


class AnalysisWorkflow:
    """Own reviewed statistical plans and deterministic execution artifacts."""

    def __init__(
        self,
        engine: ScipyAnalysisEngine,
        store: AnalysisStore,
        experiment_store: ExperimentStore,
        preparation_workflow: PreparationWorkflow,
        dataset_workflow: DatasetWorkflow,
    ) -> None:
        self._engine = engine
        self._store = store
        self._experiment_store = experiment_store
        self._preparation_workflow = preparation_workflow
        self._dataset_workflow = dataset_workflow

    def generate_plan(self, project_id: UUID) -> AnalysisWorkspace:
        experiment, contract, dataset, power = self._dependencies(project_id)
        outcome = next(
            (
                field
                for field in contract.fields
                if field.role is DataFieldRole.DEPENDENT
                and field.data_type in {DataType.INTEGER, DataType.FLOAT}
            ),
            None,
        )
        subject = next(
            (field for field in contract.fields if field.role is DataFieldRole.IDENTIFIER),
            None,
        )
        if outcome is None or subject is None:
            raise ValueError("Data contract requires numeric outcome and participant fields")

        test_type = {
            PowerTestType.INDEPENDENT_T: AnalysisTestType.WELCH_T,
            PowerTestType.PAIRED_T: AnalysisTestType.PAIRED_T,
            PowerTestType.ONE_WAY_ANOVA: AnalysisTestType.ONE_WAY_ANOVA,
            PowerTestType.CORRELATION: AnalysisTestType.PEARSON_CORRELATION,
        }[power.request.test_type]
        if (
            test_type is AnalysisTestType.PAIRED_T
            and experiment.design_type
            not in {ExperimentDesignType.WITHIN_SUBJECTS, ExperimentDesignType.MIXED}
        ):
            raise ValueError("Paired t-test requires a within-subjects or mixed design")
        if (
            test_type in {AnalysisTestType.WELCH_T, AnalysisTestType.ONE_WAY_ANOVA}
            and experiment.design_type is ExperimentDesignType.WITHIN_SUBJECTS
        ):
            raise ValueError("Current group comparison does not support repeated measures")
        alternative = {
            TestAlternative.TWO_SIDED: AnalysisAlternative.TWO_SIDED,
            TestAlternative.LARGER: AnalysisAlternative.GREATER,
            TestAlternative.SMALLER: AnalysisAlternative.LESS,
        }[power.request.alternative]
        group_field = None
        group_values: list[str] = []
        predictor_field = None
        if test_type is AnalysisTestType.PEARSON_CORRELATION:
            predictor = next(
                (
                    field
                    for field in contract.fields
                    if field.key != outcome.key
                    and field.role
                    in {DataFieldRole.INDEPENDENT, DataFieldRole.COVARIATE}
                    and field.data_type in {DataType.INTEGER, DataType.FLOAT}
                ),
                None,
            )
            if predictor is None:
                raise ValueError(
                    "Correlation analysis requires a numeric predictor in the data contract"
                )
            predictor_field = predictor.key
        else:
            condition = next(
                (field for field in contract.fields if field.role is DataFieldRole.CONDITION),
                None,
            )
            if condition is None:
                raise ValueError("Group comparison requires a condition field")
            group_field = condition.key
            group_values = condition.categories
            if (
                test_type is AnalysisTestType.ONE_WAY_ANOVA
                and len(group_values) != power.request.groups
            ):
                raise ValueError(
                    "ANOVA group count does not match the approved power analysis"
                )
            if test_type in {AnalysisTestType.WELCH_T, AnalysisTestType.PAIRED_T}:
                group_values = group_values[:2]

        original_plan = experiment.analysis_plan[0]
        content = AnalysisPlanContent(
            test_type=test_type,
            outcome_field=outcome.key,
            group_field=group_field,
            subject_field=subject.key,
            predictor_field=predictor_field,
            group_values=group_values,
            alpha=power.request.alpha,
            alternative=alternative,
            aggregation=(
                AnalysisAggregation.SUBJECT_MEAN
                if test_type is AnalysisTestType.PEARSON_CORRELATION
                else AnalysisAggregation.SUBJECT_CONDITION_MEAN
            ),
            rationale=(
                f"依据已批准功效分析选择 {test_type.value}；"
                f"实验方案原始分析说明：{original_plan.method}"
            ),
            assumptions_to_check=[
                "参与者独立性或正确配对",
                "分布与极端值",
                "组间比较时检查方差结构",
            ],
            missing_data_strategy=MissingDataStrategy.COMPLETE_CASE,
            multiplicity_strategy=original_plan.multiplicity_strategy,
        )
        self._validate_content(content, contract)
        plan = StatisticalAnalysisPlan(
            **content.model_dump(),
            project_id=project_id,
            source_experiment_id=experiment.id,
            source_experiment_hash=self._experiment_hash(experiment),
            source_contract_id=contract.id,
            source_contract_hash=self._contract_hash(contract),
            source_dataset_id=dataset.id,
            source_dataset_hash=dataset.sha256,
            generation=GenerationMetadata(
                generator="deterministic",
                model=None,
                prompt_version="analysis-plan-v1",
            ),
        )
        workspace = self._store.get(project_id) or AnalysisWorkspace(
            project_id=project_id
        )
        stale_result = (
            workspace.result.mark_stale() if workspace.result is not None else None
        )
        workspace = workspace.model_copy(
            update={"plan": plan, "result": stale_result, "updated_at": utc_now()}
        )
        self._store.save(workspace)
        return workspace

    def review_plan(
        self,
        project_id: UUID,
        request: AnalysisPlanReviewRequest,
    ) -> AnalysisWorkspace:
        _, contract, dataset, _ = self._dependencies(project_id)
        workspace = self._require_workspace(project_id)
        if workspace.plan is None:
            raise KeyError("Statistical analysis plan not found")
        self._require_current_plan_sources(workspace.plan, contract, dataset)
        self._validate_content(request.content, contract)
        plan = workspace.plan.review(request)
        result = workspace.result
        if result is not None and (
            request.status is not AnalysisStatus.APPROVED
            or result.source_plan_hash != self._plan_hash(plan)
        ):
            result = result.mark_stale()
        workspace = workspace.model_copy(
            update={"plan": plan, "result": result, "updated_at": utc_now()}
        )
        self._store.save(workspace)
        return workspace

    def execute(self, project_id: UUID) -> AnalysisWorkspace:
        _, contract, dataset, _ = self._dependencies(project_id)
        workspace = self._require_workspace(project_id)
        plan = workspace.plan
        if plan is None:
            raise KeyError("Statistical analysis plan not found")
        if plan.status is not AnalysisStatus.APPROVED:
            raise ValueError("Statistical analysis plan must be approved before execution")
        self._require_current_plan_sources(plan, contract, dataset)
        _, source = self._dataset_workflow.download(project_id, dataset.id)
        descriptives, diagnostics, test_result, rows_read, analyzed = self._engine.execute(
            AnalysisPlanContent.model_validate(
                plan.model_dump(include=set(AnalysisPlanContent.model_fields))
            ),
            source,
            contract,
        )
        result = AnalysisResult(
            project_id=project_id,
            source_plan_id=plan.id,
            source_plan_hash=self._plan_hash(plan),
            source_dataset_id=dataset.id,
            source_dataset_hash=dataset.sha256,
            descriptives=descriptives,
            diagnostics=diagnostics,
            test_result=test_result,
            rows_read=rows_read,
            observations_analyzed=analyzed,
            analysis_code_version=self._engine.code_version,
            package_versions=self._engine.package_versions,
        )
        workspace = workspace.model_copy(
            update={"result": result, "updated_at": utc_now()}
        )
        self._store.save(workspace)
        return workspace

    def review_result(
        self,
        project_id: UUID,
        request: AnalysisResultReviewRequest,
    ) -> AnalysisWorkspace:
        _, contract, dataset, _ = self._dependencies(project_id)
        workspace = self._require_workspace(project_id)
        if workspace.plan is None or workspace.result is None:
            raise KeyError("Statistical analysis result not found")
        if workspace.plan.status is not AnalysisStatus.APPROVED:
            raise ValueError("Statistical analysis plan is no longer approved")
        self._require_current_plan_sources(workspace.plan, contract, dataset)
        if workspace.result.source_plan_hash != self._plan_hash(workspace.plan):
            raise ValueError("Analysis plan changed; execute the analysis again")
        result = workspace.result.review(request)
        workspace = workspace.model_copy(
            update={"result": result, "updated_at": utc_now()}
        )
        self._store.save(workspace)
        return workspace

    def get(self, project_id: UUID) -> AnalysisWorkspace | None:
        workspace = self._store.get(project_id)
        if workspace is None:
            return None
        dataset: DatasetVersion | None = None
        try:
            experiment, contract, dataset, _ = self._dependencies(project_id)
            current = (
                workspace.plan is not None
                and workspace.plan.source_experiment_id == experiment.id
                and workspace.plan.source_experiment_hash == self._experiment_hash(experiment)
                and workspace.plan.source_contract_id == contract.id
                and workspace.plan.source_contract_hash == self._contract_hash(contract)
                and workspace.plan.source_dataset_id == dataset.id
                and workspace.plan.source_dataset_hash == dataset.sha256
            )
        except (KeyError, ValueError):
            current = False
        changed = False
        plan = workspace.plan
        result = workspace.result
        if plan is not None and not current and plan.status is not AnalysisStatus.STALE:
            plan = plan.mark_stale()
            changed = True
        if result is not None:
            result_current = (
                current
                and plan is not None
                and dataset is not None
                and plan.status is AnalysisStatus.APPROVED
                and result.source_plan_hash == self._plan_hash(plan)
                and result.source_dataset_id == dataset.id
                and result.source_dataset_hash == dataset.sha256
            )
            if not result_current and result.status is not AnalysisStatus.STALE:
                result = result.mark_stale()
                changed = True
        if changed:
            workspace = workspace.model_copy(
                update={"plan": plan, "result": result, "updated_at": utc_now()}
            )
            self._store.save(workspace)
        return workspace

    def _dependencies(
        self, project_id: UUID
    ) -> tuple[ExperimentPlan, DataContract, DatasetVersion, PowerAnalysis]:
        experiment = self._experiment_store.get_by_project(project_id)
        if experiment is None:
            raise KeyError("Experiment plan not found")
        if experiment.status is not ExperimentStatus.APPROVED:
            raise ValueError("Experiment plan must be approved")
        preparation = self._preparation_workflow.get(project_id)
        if preparation is None or preparation.data_contract is None:
            raise KeyError("Data contract not found")
        if preparation.power_analysis is None:
            raise KeyError("Power analysis not found")
        contract = preparation.data_contract
        power = preparation.power_analysis
        if contract.status is not PreparationStatus.APPROVED:
            raise ValueError("Data contract must be approved")
        if power.status is not PreparationStatus.APPROVED:
            raise ValueError("Power analysis must be approved")
        registry = self._dataset_workflow.get(project_id)
        if registry is None or registry.active_dataset_id is None:
            raise ValueError("An analysis-ready dataset is required")
        dataset = next(
            item for item in registry.datasets if item.id == registry.active_dataset_id
        )
        if dataset.status is not DatasetStatus.ANALYSIS_READY:
            raise ValueError("Active dataset is not analysis ready")
        return experiment, contract, dataset, power

    def _validate_content(self, content: AnalysisPlanContent, contract: DataContract) -> None:
        fields = {field.key: field for field in contract.fields}
        required = [content.outcome_field, content.subject_field]
        if content.group_field:
            required.append(content.group_field)
        if content.predictor_field:
            required.append(content.predictor_field)
        if any(key not in fields for key in required):
            raise ValueError("Analysis plan references a field outside the data contract")
        if fields[content.outcome_field].data_type not in {DataType.INTEGER, DataType.FLOAT}:
            raise ValueError("Outcome field must be numeric")
        if content.predictor_field and fields[content.predictor_field].data_type not in {
            DataType.INTEGER,
            DataType.FLOAT,
        }:
            raise ValueError("Correlation predictor must be numeric")
        if content.group_field:
            group = fields[content.group_field]
            if group.data_type is not DataType.CATEGORY:
                raise ValueError("Group field must be categorical")
            if not set(content.group_values).issubset(group.categories):
                raise ValueError("Selected groups must exist in the data contract")

    def _require_workspace(self, project_id: UUID) -> AnalysisWorkspace:
        workspace = self._store.get(project_id)
        if workspace is None:
            raise KeyError(f"Analysis workspace for project {project_id} not found")
        return workspace

    def _require_current_plan_sources(
        self,
        plan: StatisticalAnalysisPlan,
        contract: DataContract,
        dataset: DatasetVersion,
    ) -> None:
        if (
            plan.source_contract_id != contract.id
            or plan.source_contract_hash != self._contract_hash(contract)
            or plan.source_dataset_id != dataset.id
            or plan.source_dataset_hash != dataset.sha256
        ):
            raise ValueError("Analysis sources changed; generate a new plan")

    @staticmethod
    def _hash_content(content: object) -> str:
        canonical = json.dumps(
            content.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def _experiment_hash(cls, experiment: ExperimentPlan) -> str:
        return cls._hash_content(
            ExperimentPlanContent.model_validate(
                experiment.model_dump(include=set(ExperimentPlanContent.model_fields))
            )
        )

    @classmethod
    def _contract_hash(cls, contract: DataContract) -> str:
        return cls._hash_content(
            DataContractContent.model_validate(
                contract.model_dump(include=set(DataContractContent.model_fields))
            )
        )

    @classmethod
    def _plan_hash(cls, plan: StatisticalAnalysisPlan) -> str:
        return cls._hash_content(
            AnalysisPlanContent.model_validate(
                plan.model_dump(include=set(AnalysisPlanContent.model_fields))
            )
        )
