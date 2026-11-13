import csv
from io import StringIO
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters.scipy_analysis_engine import ScipyAnalysisEngine
from app.adapters.sqlite_analysis_store import SQLiteAnalysisStore
from app.adapters.sqlite_experiment_store import SQLiteExperimentStore
from app.domain.analysis import (
    AnalysisPlanContent,
    AnalysisPlanReviewRequest,
    AnalysisResultReviewRequest,
    AnalysisStatus,
    AnalysisTestType,
)
from app.domain.dataset import DatasetReviewRequest, DatasetStatus
from app.domain.preparation import (
    DataFieldRole,
    DataType,
    PowerAnalysisRequest,
    PowerAnalysisReviewRequest,
    PowerTestType,
    PreparationStatus,
)
from app.transport.analysis_http import create_analysis_router
from app.workflows.analysis_workflow import AnalysisWorkflow
from tests.test_dataset_workflow import build_dataset_workflow


def analysis_csv(contract, paired: bool = True, participants: int = 12) -> bytes:
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow([field.key for field in contract.fields])
    conditions = next(
        field.categories
        for field in contract.fields
        if field.role is DataFieldRole.CONDITION
    )
    for participant_index in range(1, participants + 1):
        selected_conditions = (
            conditions[:2]
            if paired
            else [conditions[(participant_index - 1) % 2]]
        )
        for condition in selected_conditions:
            condition_effect_index = conditions.index(condition)
            values: list[str] = []
            for field in contract.fields:
                if field.role is DataFieldRole.IDENTIFIER:
                    value = f"P{participant_index:03d}"
                elif field.role is DataFieldRole.CONDITION:
                    value = condition
                elif field.role is DataFieldRole.TRIAL:
                    value = "1"
                elif field.data_type is DataType.DATETIME:
                    value = "2026-11-13T10:00:00+08:00"
                elif field.data_type is DataType.CATEGORY:
                    value = condition if condition in field.categories else field.categories[0]
                elif field.data_type is DataType.INTEGER:
                    value = str(participant_index)
                elif field.data_type is DataType.FLOAT:
                    value = str(
                        10
                        + participant_index * 0.11
                        - condition_effect_index * (2 + participant_index * 0.03)
                    )
                elif field.data_type is DataType.BOOLEAN:
                    value = "true"
                else:
                    value = f"value-{participant_index}"
                values.append(value)
            writer.writerow(values)
    return ("\ufeff" + stream.getvalue()).encode("utf-8")


def build_analysis_workflow(
    tmp_path: Path,
    clarification_answers: dict[str, str],
):
    dataset_workflow, preparation_workflow, project, contract = build_dataset_workflow(
        tmp_path,
        clarification_answers,
    )
    preparation_workflow.calculate_power(
        project.id,
        PowerAnalysisRequest(
            test_type=PowerTestType.PAIRED_T,
            effect_size=0.5,
            alpha=0.05,
            target_power=0.8,
            attrition_rate=0.1,
        ),
    )
    preparation_workflow.review_power(
        project.id,
        PowerAnalysisReviewRequest(
            status=PreparationStatus.APPROVED,
            note="批准用于确定性统计执行",
        ),
    )
    registry = dataset_workflow.upload(
        project.id,
        "analysis.csv",
        "text/csv",
        analysis_csv(contract),
    )
    dataset_workflow.review(
        project.id,
        registry.datasets[0].id,
        DatasetReviewRequest(
            status=DatasetStatus.ANALYSIS_READY,
            note="质量报告已复核",
        ),
    )
    workflow = AnalysisWorkflow(
        ScipyAnalysisEngine(),
        SQLiteAnalysisStore(tmp_path / "preparation.db"),
        SQLiteExperimentStore(tmp_path / "preparation.db"),
        preparation_workflow,
        dataset_workflow,
    )
    return workflow, dataset_workflow, preparation_workflow, project, contract


def test_reviewed_plan_executes_and_result_is_approvable(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    workflow, _, _, project, _ = build_analysis_workflow(
        tmp_path,
        clarification_answers,
    )
    workspace = workflow.generate_plan(project.id)
    assert workspace.plan.test_type is AnalysisTestType.PAIRED_T
    content = AnalysisPlanContent.model_validate(
        workspace.plan.model_dump(include=set(AnalysisPlanContent.model_fields))
    )
    workspace = workflow.review_plan(
        project.id,
        AnalysisPlanReviewRequest(
            content=content,
            status=AnalysisStatus.APPROVED,
            note="核对字段、聚合层级和检验方向",
        ),
    )
    workspace = workflow.execute(project.id)
    assert workspace.result is not None
    assert workspace.result.test_result.test_name == "配对样本 t 检验"
    assert workspace.result.test_result.p_value < 0.05
    assert workspace.result.observations_analyzed == 12
    assert workspace.result.package_versions["scipy"]
    workspace = workflow.review_result(
        project.id,
        AnalysisResultReviewRequest(
            status=AnalysisStatus.APPROVED,
            note="已结合诊断和实际意义复核",
        ),
    )
    assert workspace.result.status is AnalysisStatus.APPROVED


def test_new_active_dataset_marks_plan_and_result_stale(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    workflow, dataset_workflow, _, project, contract = build_analysis_workflow(
        tmp_path,
        clarification_answers,
    )
    workspace = workflow.generate_plan(project.id)
    content = AnalysisPlanContent.model_validate(
        workspace.plan.model_dump(include=set(AnalysisPlanContent.model_fields))
    )
    workflow.review_plan(
        project.id,
        AnalysisPlanReviewRequest(content=content, status=AnalysisStatus.APPROVED),
    )
    workflow.execute(project.id)
    registry = dataset_workflow.upload(
        project.id,
        "analysis-v2.csv",
        "text/csv",
        analysis_csv(contract, participants=14),
    )
    second = registry.datasets[-1]
    dataset_workflow.review(
        project.id,
        second.id,
        DatasetReviewRequest(
            status=DatasetStatus.ANALYSIS_READY,
            note="选择新的分析数据版本",
        ),
    )
    stale = workflow.get(project.id)
    assert stale.plan.status is AnalysisStatus.STALE
    assert stale.result.status is AnalysisStatus.STALE


def test_analysis_http_flow(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    workflow, _, _, project, _ = build_analysis_workflow(
        tmp_path,
        clarification_answers,
    )
    app = FastAPI()
    app.include_router(create_analysis_router(workflow), prefix="/api")
    client = TestClient(app)
    generated = client.post(f"/api/projects/{project.id}/analysis/plan")
    assert generated.status_code == 200
    plan = generated.json()["plan"]
    content = {key: plan[key] for key in AnalysisPlanContent.model_fields}
    approved = client.put(
        f"/api/projects/{project.id}/analysis/plan",
        json={"content": content, "status": "approved", "note": "批准分析计划"},
    )
    assert approved.status_code == 200
    executed = client.post(f"/api/projects/{project.id}/analysis/run")
    assert executed.status_code == 200
    assert executed.json()["result"]["test_result"]["p_value"] < 0.05


def test_scipy_engine_supports_welch_and_anova(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    _, _, _, _, contract = build_analysis_workflow(tmp_path, clarification_answers)
    source = analysis_csv(contract, paired=False, participants=20)
    outcome = next(
        field.key
        for field in contract.fields
        if field.role is DataFieldRole.DEPENDENT
    )
    condition = next(
        field
        for field in contract.fields
        if field.role is DataFieldRole.CONDITION
    )
    engine = ScipyAnalysisEngine()
    for test_type in (AnalysisTestType.WELCH_T, AnalysisTestType.ONE_WAY_ANOVA):
        plan = AnalysisPlanContent(
            test_type=test_type,
            outcome_field=outcome,
            group_field=condition.key,
            subject_field="participant_id",
            group_values=condition.categories[:2],
            alpha=0.05,
            alternative="greater" if test_type is AnalysisTestType.WELCH_T else "two-sided",
            aggregation="subject_condition_mean",
            rationale="验证确定性统计执行",
            assumptions_to_check=["正态性", "方差结构"],
            missing_data_strategy="complete_case",
            multiplicity_strategy="单一主要比较无需校正",
        )
        _, _, result, _, analyzed = engine.execute(plan, source, contract)
        assert result.p_value < 0.05
        assert analyzed == 20


def test_scipy_engine_supports_numeric_predictor_correlation(
    tmp_path: Path,
    clarification_answers: dict[str, str],
) -> None:
    _, _, _, _, contract = build_analysis_workflow(tmp_path, clarification_answers)
    fields = [
        field.model_copy(update={"data_type": DataType.FLOAT, "categories": []})
        if field.role is DataFieldRole.INDEPENDENT
        else field
        for field in contract.fields
    ]
    contract = contract.model_copy(update={"fields": fields})
    predictor = next(field for field in fields if field.role is DataFieldRole.INDEPENDENT)
    outcome = next(field for field in fields if field.role is DataFieldRole.DEPENDENT)
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow([field.key for field in fields])
    for index in range(1, 13):
        row: list[str] = []
        for field in fields:
            if field.role is DataFieldRole.IDENTIFIER:
                value = f"P{index:03d}"
            elif field.role is DataFieldRole.CONDITION:
                value = field.categories[0]
            elif field.role is DataFieldRole.TRIAL:
                value = "1"
            elif field.data_type is DataType.DATETIME:
                value = "2026-11-13T10:00:00+08:00"
            elif field.key == predictor.key:
                value = str(index)
            elif field.key == outcome.key:
                value = str(index * 1.8 + (index % 3) * 0.1)
            elif field.data_type is DataType.FLOAT:
                value = str(index + 0.25)
            elif field.data_type is DataType.INTEGER:
                value = str(index)
            elif field.data_type is DataType.CATEGORY:
                value = field.categories[0]
            else:
                value = f"value-{index}"
            row.append(value)
        writer.writerow(row)
    plan = AnalysisPlanContent(
        test_type=AnalysisTestType.PEARSON_CORRELATION,
        outcome_field=outcome.key,
        subject_field="participant_id",
        predictor_field=predictor.key,
        alpha=0.05,
        aggregation="subject_mean",
        rationale="验证数值型预测字段的相关分析",
        assumptions_to_check=["线性关系", "极端值"],
        missing_data_strategy="complete_case",
        multiplicity_strategy="单一主要分析无需校正",
    )
    _, _, result, _, analyzed = ScipyAnalysisEngine().execute(
        plan,
        stream.getvalue().encode("utf-8"),
        contract,
    )
    assert result.test_name == "Pearson 相关检验"
    assert result.effect_size > 0.99
    assert result.p_value < 0.001
    assert analyzed == 12
