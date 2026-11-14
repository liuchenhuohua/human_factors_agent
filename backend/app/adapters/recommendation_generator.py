import json
from uuid import uuid4

from app.adapters.openai_responses import (
    OpenAIResponsesGenerator,
    StructuredGenerationError,
)
from app.domain.analysis import AnalysisResult
from app.domain.evidence import AppraisalConfidence, EvidenceSynthesis
from app.domain.experiment import ExperimentPlan, VariableRole
from app.domain.recommendation import (
    ConclusionDirection,
    HumanFactorsConclusion,
    HumanFactorsRecommendation,
    RecommendationCategory,
    RecommendationPriority,
    RecommendationReportContent,
)
from app.domain.recommendation_ports import RecommendationGenerationError


class RuleBasedRecommendationGenerator:
    """Create conservative, traceable advice without inventing intervention effects."""

    prompt_version = "rule-recommendation-v1"
    generator_name = "rule-based"
    model = None

    def generate(
        self,
        synthesis: EvidenceSynthesis,
        experiment: ExperimentPlan,
        result: AnalysisResult,
    ) -> RecommendationReportContent:
        evidence_ids = [row.evidence_item_id for row in synthesis.matrix]
        if not evidence_ids:
            raise RecommendationGenerationError("Approved evidence matrix is empty")
        test = result.test_result
        failed_diagnostics = [
            diagnostic.name
            for diagnostic in result.diagnostics
            if diagnostic.passed is False
        ]
        confidence = self._confidence(synthesis, bool(failed_diagnostics))
        independent = next(
            (
                variable.name
                for variable in experiment.variables
                if variable.role is VariableRole.INDEPENDENT
            ),
            "目标人因因素",
        )
        outcome = next(
            (
                variable.name
                for variable in experiment.variables
                if variable.role is VariableRole.DEPENDENT
            ),
            test.estimate_name,
        )
        interval = (
            f"，{int((test.confidence_level or 0.95) * 100)}% CI "
            f"[{test.confidence_interval[0]:.3g}, {test.confidence_interval[1]:.3g}]"
            if test.confidence_interval
            else ""
        )
        statistical_basis = (
            f"{test.test_name}：{test.statistic_name}={test.statistic:.3g}，"
            f"p={test.p_value:.4g}，{test.effect_size_name}={test.effect_size:.3g}"
            f"{interval}；分析了 {result.observations_analyzed} 个参与者级观测。"
        )
        direction = (
            ConclusionDirection.SUPPORTED
            if test.significant
            else ConclusionDirection.INCONCLUSIVE
        )
        conclusion_statement = (
            f"当前数据在预先批准的分析下支持{independent}与{outcome}存在可检测差异或关联。"
            if test.significant
            else (
                f"当前数据未提供足够统计证据确认{independent}与{outcome}存在差异或关联；"
                "这不等同于证明没有效应。"
            )
        )
        limitations = self._limitations(
            synthesis,
            experiment,
            failed_diagnostics,
        )
        conclusion = HumanFactorsConclusion(
            statement=conclusion_statement,
            direction=direction,
            evidence_item_ids=evidence_ids,
            analysis_result_id=result.id,
            statistical_basis=statistical_basis,
            practical_significance=(
                f"观察效应量为 {test.effect_size_name}={test.effect_size:.3g}。"
                "是否达到实际重要程度，必须与预先定义的安全、绩效或体验阈值比较，"
                "不能仅由 p 值判断。"
            ),
            confidence=confidence,
            applicability=(
                "；".join(synthesis.transferability_notes)
                or "仅适用于当前实验定义的人群、任务、条件和测量范围。"
            ),
            limitations=limitations,
        )

        constraints = [*synthesis.cautions, *experiment.uncertainties][:8]
        if not constraints:
            constraints = ["实施前需核对现场安全、资源和组织约束"]
        first_id, second_id, third_id = uuid4(), uuid4(), uuid4()
        recommendations = [
            HumanFactorsRecommendation(
                id=first_id,
                title=f"分阶段验证{independent}的设计调整",
                action=(
                    f"在受控、可回退的小规模试点中比较已批准实验条件，持续监测{outcome}；"
                    + (
                        "只有达到预先定义的实际重要阈值且未增加安全风险时，才逐步扩大实施。"
                        if test.significant
                        else "在获得更精确证据前，不据此进行不可逆或大范围改变。"
                    )
                ),
                category=RecommendationCategory.WORK_SYSTEM_DESIGN,
                priority=(
                    RecommendationPriority.HIGH
                    if test.significant
                    else RecommendationPriority.MEDIUM
                ),
                risk_addressed="未经现场验证即推广设计改变，可能造成绩效下降、负荷转移或新安全风险",
                rationale=(
                    f"证据综合与当前 {test.test_name} 为试点决策提供依据，但仍存在适用边界。"
                ),
                evidence_item_ids=evidence_ids,
                analysis_result_id=result.id,
                expected_benefit=f"在控制实施风险的同时验证{outcome}是否获得具有实际意义的改善",
                implementation_steps=[
                    "定义最小实际重要差异、安全停止阈值和回退条件",
                    "选择代表性参与者与任务，保留当前方案作为对照",
                    "按批准方案执行试点并记录偏差、不良事件和情境变量",
                    "由人因、业务与安全负责人共同决定继续、调整或停止",
                ],
                verification_metrics=[
                    outcome,
                    test.effect_size_name,
                    "不良事件、任务失败和退出率",
                    "不同人群与场景下结果的一致性",
                ],
                constraints=constraints,
                confidence=confidence,
            ),
            HumanFactorsRecommendation(
                id=second_id,
                title="建立人因与安全监测护栏",
                action=(
                    "在任何设计变更前固定指标定义、采集时点和异常处理规则；实施期间同时监测"
                    "主要结局、工作负荷、错误、退出和不良事件，不以单一平均值替代风险判断。"
                ),
                category=RecommendationCategory.MONITORING,
                priority=RecommendationPriority.HIGH,
                risk_addressed="平均绩效改善可能掩盖个体伤害、工作负荷上升或低频高后果事件",
                rationale="统计结果只覆盖批准的主要分析，持续监测用于识别未被单一检验覆盖的风险",
                evidence_item_ids=evidence_ids,
                analysis_result_id=result.id,
                expected_benefit="更早发现收益与风险的权衡，保留可审计的停止和回退依据",
                implementation_steps=[
                    "锁定指标口径、责任人、复核频率和告警阈值",
                    "建立按人群、班次和任务情境分层的质量看板",
                    "达到停止阈值时暂停扩展并启动人因复盘",
                ],
                verification_metrics=[
                    "主要结局及其置信区间",
                    "数据缺失率与协议偏差",
                    "安全事件、错误率和主观工作负荷",
                ],
                constraints=constraints,
                confidence=confidence,
            ),
            HumanFactorsRecommendation(
                id=third_id,
                title="在推广前验证适用边界",
                action=(
                    "在不同经验水平、班次、任务复杂度或现场条件下重复关键比较，"
                    "明确哪些人群和情境可以沿用当前结论，哪些需要重新设计。"
                ),
                category=RecommendationCategory.FURTHER_RESEARCH,
                priority=RecommendationPriority.MEDIUM,
                risk_addressed="把单一研究场景的结果外推到不同人员和工作系统会产生错误决策",
                rationale="证据综合保留了可迁移性说明和证据缺口，当前统计结果不能消除这些限制",
                evidence_item_ids=evidence_ids,
                analysis_result_id=result.id,
                expected_benefit="形成明确的适用范围并减少跨场景推广失败",
                implementation_steps=[
                    "列出与当前样本和任务差异最大的目标场景",
                    "为关键亚组预先定义一致的结局和停止规则",
                    "比较效应方向、精度和安全指标后再决定推广范围",
                ],
                verification_metrics=[
                    "各亚组效应量与置信区间",
                    "场景间测量等价性",
                    "实施偏差和安全事件差异",
                ],
                constraints=constraints,
                confidence=confidence,
            ),
        ]
        return RecommendationReportContent(
            executive_summary=(
                f"本报告综合 {len(synthesis.matrix)} 条已批准证据、已批准实验方案和"
                f"统计结果。{conclusion_statement} 建议以可回退试点、持续安全监测和"
                "适用边界验证为实施前提，而不是仅依据统计显著性直接全面推广。"
            ),
            conclusions=[conclusion],
            recommendations=recommendations,
            implementation_sequence=[first_id, second_id, third_id],
            monitoring_plan=[
                "实施前锁定实际重要阈值、停止规则和回退责任人",
                "同时报告点估计、置信区间、效应量、数据质量和诊断问题",
                "按人群与任务情境分层复核收益、负荷和安全风险",
                "任何上游证据、实验方案或数据版本变化后重新生成报告",
            ],
            report_limitations=limitations,
        )

    @staticmethod
    def _confidence(
        synthesis: EvidenceSynthesis,
        failed_diagnostics: bool,
    ) -> AppraisalConfidence:
        confidences = {row.appraisal_confidence for row in synthesis.matrix}
        if failed_diagnostics or confidences & {
            AppraisalConfidence.LOW,
            AppraisalConfidence.UNCLEAR,
        }:
            return AppraisalConfidence.LOW
        return AppraisalConfidence.MODERATE

    @staticmethod
    def _limitations(
        synthesis: EvidenceSynthesis,
        experiment: ExperimentPlan,
        failed_diagnostics: list[str],
    ) -> list[str]:
        limitations = [
            *synthesis.evidence_gaps,
            *synthesis.cautions,
            *experiment.uncertainties,
        ]
        if failed_diagnostics:
            limitations.append(
                f"统计诊断存在需复核项目：{'、'.join(failed_diagnostics)}"
            )
        limitations.append("统计关联或组间差异不能脱离实验执行质量自动解释为普遍因果效应")
        return list(dict.fromkeys(limitations))[:20]


class OpenAIRecommendationGenerator:
    prompt_version = "recommendation-v1"
    generator_name = "openai"

    def __init__(self, generator: OpenAIResponsesGenerator) -> None:
        self._generator = generator
        self.model = generator.model

    def generate(
        self,
        synthesis: EvidenceSynthesis,
        experiment: ExperimentPlan,
        result: AnalysisResult,
    ) -> RecommendationReportContent:
        try:
            return self._generator.generate(
                RecommendationReportContent,
                schema_name="human_factors_recommendation_report",
                system_prompt=(
                    "你是审慎的人因工程决策助手。只能使用提供的已批准证据综合、实验方案"
                    "和统计结果。每条结论和建议必须引用真实 evidence_item_ids 和当前"
                    "analysis_result_id。不得把统计显著等同于实际重要或普遍因果关系，不得"
                    "虚构阈值、成本、收益或风险。建议必须可回退、包含实施步骤、验证指标、"
                    "约束和适用边界。保留冲突、诊断问题和不确定性。"
                ),
                user_prompt=json.dumps(
                    {
                        "approved_synthesis": synthesis.model_dump(mode="json"),
                        "approved_experiment": experiment.model_dump(mode="json"),
                        "approved_analysis_result": result.model_dump(mode="json"),
                    },
                    ensure_ascii=False,
                ),
            )
        except StructuredGenerationError as error:
            raise RecommendationGenerationError(str(error)) from error
