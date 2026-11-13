import csv
import math
from collections import defaultdict
from io import StringIO

import numpy as np
import scipy
from scipy import stats

from app.domain.analysis import (
    AnalysisPlanContent,
    AnalysisTestType,
    AssumptionDiagnostic,
    GroupDescriptive,
    StatisticalTestResult,
)
from app.domain.preparation import DataContract


class AnalysisExecutionError(ValueError):
    pass


class ScipyAnalysisEngine:
    """Execute a reviewed plan and return deterministic, versioned statistics."""

    code_version = "scipy-analysis-v1"

    @property
    def package_versions(self) -> dict[str, str]:
        return {"numpy": np.__version__, "scipy": scipy.__version__}

    def execute(
        self,
        plan: AnalysisPlanContent,
        content: bytes,
        contract: DataContract,
    ) -> tuple[
        list[GroupDescriptive],
        list[AssumptionDiagnostic],
        StatisticalTestResult,
        int,
        int,
    ]:
        rows = list(csv.DictReader(StringIO(content.decode("utf-8-sig"), newline="")))
        if plan.test_type is AnalysisTestType.PEARSON_CORRELATION:
            descriptives, diagnostics, result, analyzed = self._correlation(
                plan, rows, contract
            )
        else:
            descriptives, diagnostics, result, analyzed = self._group_comparison(
                plan, rows, contract
            )
        return descriptives, diagnostics, result, len(rows), analyzed

    def _group_comparison(
        self,
        plan: AnalysisPlanContent,
        rows: list[dict[str, str]],
        contract: DataContract,
    ) -> tuple[
        list[GroupDescriptive],
        list[AssumptionDiagnostic],
        StatisticalTestResult,
        int,
    ]:
        assert plan.group_field is not None
        field_map = {field.key: field for field in contract.fields}
        outcome_field = field_map[plan.outcome_field]
        subject_field = field_map[plan.subject_field]
        group_field = field_map[plan.group_field]
        values: dict[str, dict[str, list[float]]] = {
            group: defaultdict(list) for group in plan.group_values
        }
        for row in rows:
            group = (row.get(plan.group_field) or "").strip()
            subject = (row.get(plan.subject_field) or "").strip()
            outcome = (row.get(plan.outcome_field) or "").strip()
            if group not in values:
                continue
            if self._missing(subject, subject_field) or self._missing(group, group_field):
                continue
            if self._missing(outcome, outcome_field):
                continue
            values[group][subject].append(float(outcome))
        aggregated = {
            group: {
                subject: float(np.mean(observations))
                for subject, observations in subjects.items()
            }
            for group, subjects in values.items()
        }

        diagnostics: list[AssumptionDiagnostic] = []
        if plan.test_type is AnalysisTestType.PAIRED_T:
            first, second = plan.group_values
            paired_subjects = sorted(set(aggregated[first]) & set(aggregated[second]))
            if len(paired_subjects) < 2:
                raise AnalysisExecutionError("Paired t-test requires at least two complete pairs")
            arrays = [
                np.asarray([aggregated[group][subject] for subject in paired_subjects])
                for group in (first, second)
            ]
            differences = arrays[0] - arrays[1]
            diagnostics.append(self._normality(differences, "配对差值", plan.alpha))
            diagnostics.append(
                AssumptionDiagnostic(
                    name="配对完整性",
                    statistic=float(len(paired_subjects)),
                    passed=True,
                    interpretation=f"使用 {len(paired_subjects)} 名同时具有两个条件数据的参与者",
                )
            )
            descriptives = [
                self._describe(group, array)
                for group, array in zip(plan.group_values, arrays)
            ]
            result = stats.ttest_rel(
                arrays[0], arrays[1], alternative=plan.alternative.value
            )
            difference_mean = float(np.mean(differences))
            difference_sd = float(np.std(differences, ddof=1))
            if difference_sd == 0:
                raise AnalysisExecutionError("Paired differences have zero variance")
            effect = difference_mean / difference_sd
            confidence = stats.ttest_rel(
                arrays[0], arrays[1], alternative="two-sided"
            ).confidence_interval(confidence_level=0.95)
            test_result = self._test_result(
                plan,
                "配对样本 t 检验",
                "t",
                float(result.statistic),
                float(result.pvalue),
                [float(result.df)],
                f"{first} - {second} 均值差",
                difference_mean,
                [float(confidence.low), float(confidence.high)],
                "Cohen's dz",
                effect,
            )
            return descriptives, diagnostics, test_result, len(paired_subjects)

        arrays = [
            np.asarray(list(aggregated[group].values()), dtype=float)
            for group in plan.group_values
        ]
        if any(len(array) < 2 for array in arrays):
            raise AnalysisExecutionError("Each group requires at least two participants")
        descriptives = [
            self._describe(group, array)
            for group, array in zip(plan.group_values, arrays)
        ]
        for group, array in zip(plan.group_values, arrays):
            diagnostics.append(self._normality(array, group, plan.alpha))
        diagnostics.append(self._variance_diagnostic(arrays, plan.alpha))
        overlap = self._participant_overlap(aggregated)
        diagnostics.append(
            AssumptionDiagnostic(
                name="组间参与者独立性",
                statistic=float(overlap),
                passed=overlap == 0,
                interpretation=(
                    "各组参与者没有重叠"
                    if overlap == 0
                    else f"发现 {overlap} 名参与者出现在多个组中"
                ),
            )
        )

        if plan.test_type is AnalysisTestType.WELCH_T:
            first, second = plan.group_values
            result = stats.ttest_ind(
                arrays[0],
                arrays[1],
                equal_var=False,
                alternative=plan.alternative.value,
            )
            difference = float(np.mean(arrays[0]) - np.mean(arrays[1]))
            confidence = stats.ttest_ind(
                arrays[0], arrays[1], equal_var=False, alternative="two-sided"
            ).confidence_interval(confidence_level=0.95)
            effect = self._hedges_g(arrays[0], arrays[1])
            test_result = self._test_result(
                plan,
                "Welch 独立样本 t 检验",
                "t",
                float(result.statistic),
                float(result.pvalue),
                [float(result.df)],
                f"{first} - {second} 均值差",
                difference,
                [float(confidence.low), float(confidence.high)],
                "Hedges' g",
                effect,
            )
            return descriptives, diagnostics, test_result, sum(map(len, arrays))

        result = stats.f_oneway(*arrays, equal_var=True)
        statistic = float(result.statistic)
        p_value = float(result.pvalue)
        if not math.isfinite(statistic) or not math.isfinite(p_value):
            raise AnalysisExecutionError("ANOVA could not be computed from constant data")
        all_values = np.concatenate(arrays)
        grand_mean = float(np.mean(all_values))
        between = sum(
            len(array) * (float(np.mean(array)) - grand_mean) ** 2 for array in arrays
        )
        total = float(np.sum((all_values - grand_mean) ** 2))
        if total == 0:
            raise AnalysisExecutionError("Outcome has zero total variance")
        eta_squared = float(between / total)
        test_result = self._test_result(
            plan,
            "单因素方差分析",
            "F",
            statistic,
            p_value,
            [float(len(arrays) - 1), float(len(all_values) - len(arrays))],
            "组间平方和",
            float(between),
            None,
            "η²",
            eta_squared,
        )
        return descriptives, diagnostics, test_result, len(all_values)

    def _correlation(
        self,
        plan: AnalysisPlanContent,
        rows: list[dict[str, str]],
        contract: DataContract,
    ) -> tuple[
        list[GroupDescriptive],
        list[AssumptionDiagnostic],
        StatisticalTestResult,
        int,
    ]:
        assert plan.predictor_field is not None
        field_map = {field.key: field for field in contract.fields}
        predictor_field = field_map[plan.predictor_field]
        outcome_field = field_map[plan.outcome_field]
        subject_field = field_map[plan.subject_field]
        by_subject: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for row in rows:
            subject = (row.get(plan.subject_field) or "").strip()
            predictor = (row.get(plan.predictor_field) or "").strip()
            outcome = (row.get(plan.outcome_field) or "").strip()
            if any(
                (
                    self._missing(subject, subject_field),
                    self._missing(predictor, predictor_field),
                    self._missing(outcome, outcome_field),
                )
            ):
                continue
            by_subject[subject].append((float(predictor), float(outcome)))
        pairs = np.asarray(
            [
                (float(np.mean([pair[0] for pair in values])), float(np.mean([pair[1] for pair in values])))
                for _, values in sorted(by_subject.items())
            ]
        )
        if len(pairs) < 4:
            raise AnalysisExecutionError("Pearson correlation requires at least four participants")
        predictor = pairs[:, 0]
        outcome = pairs[:, 1]
        if np.std(predictor, ddof=1) == 0 or np.std(outcome, ddof=1) == 0:
            raise AnalysisExecutionError("Correlation variables must both vary")
        result = stats.pearsonr(
            predictor, outcome, alternative=plan.alternative.value
        )
        confidence = result.confidence_interval(confidence_level=0.95)
        descriptives = [
            self._describe(plan.predictor_field, predictor),
            self._describe(plan.outcome_field, outcome),
        ]
        diagnostics = [
            self._normality(predictor, plan.predictor_field, plan.alpha),
            self._normality(outcome, plan.outcome_field, plan.alpha),
            AssumptionDiagnostic(
                name="成对完整观测",
                statistic=float(len(pairs)),
                passed=True,
                interpretation=f"按参与者聚合后使用 {len(pairs)} 对完整观测",
            ),
        ]
        test_result = self._test_result(
            plan,
            "Pearson 相关检验",
            "r",
            float(result.statistic),
            float(result.pvalue),
            [float(len(pairs) - 2)],
            "相关系数",
            float(result.statistic),
            [float(confidence.low), float(confidence.high)],
            "Pearson's r",
            float(result.statistic),
        )
        return descriptives, diagnostics, test_result, len(pairs)

    @staticmethod
    def _missing(value: str, field) -> bool:
        return not value or value in field.missing_values

    @staticmethod
    def _describe(group: str, values: np.ndarray) -> GroupDescriptive:
        return GroupDescriptive(
            group=group,
            n=len(values),
            mean=float(np.mean(values)),
            standard_deviation=(
                float(np.std(values, ddof=1)) if len(values) > 1 else None
            ),
            median=float(np.median(values)),
            minimum=float(np.min(values)),
            maximum=float(np.max(values)),
        )

    @staticmethod
    def _normality(
        values: np.ndarray,
        label: str,
        alpha: float,
    ) -> AssumptionDiagnostic:
        if len(values) < 3 or len(values) > 5000:
            return AssumptionDiagnostic(
                name=f"{label} 正态性",
                passed=None,
                interpretation="样本量不在 Shapiro-Wilk 适用的 3–5000 范围内，未计算",
            )
        result = stats.shapiro(values)
        statistic = float(result.statistic)
        p_value = float(result.pvalue)
        if not math.isfinite(p_value):
            return AssumptionDiagnostic(
                name=f"{label} 正态性",
                statistic=statistic if math.isfinite(statistic) else None,
                passed=None,
                interpretation="数据缺少变化，正态性诊断不可用",
            )
        return AssumptionDiagnostic(
            name=f"{label} 正态性",
            statistic=statistic,
            p_value=p_value,
            passed=p_value >= alpha,
            interpretation=(
                "未发现显著偏离正态分布"
                if p_value >= alpha
                else "发现显著偏离正态分布，需结合图形和稳健分析判断"
            ),
        )

    @staticmethod
    def _variance_diagnostic(
        arrays: list[np.ndarray],
        alpha: float,
    ) -> AssumptionDiagnostic:
        result = stats.levene(*arrays, center="median")
        statistic = float(result.statistic)
        p_value = float(result.pvalue)
        return AssumptionDiagnostic(
            name="方差齐性（Brown-Forsythe）",
            statistic=statistic if math.isfinite(statistic) else None,
            p_value=p_value if math.isfinite(p_value) else None,
            passed=p_value >= alpha if math.isfinite(p_value) else None,
            interpretation=(
                "未发现显著方差差异"
                if math.isfinite(p_value) and p_value >= alpha
                else "方差齐性可能不满足；t 检验使用 Welch 校正，ANOVA 结果需谨慎"
            ),
        )

    @staticmethod
    def _participant_overlap(aggregated: dict[str, dict[str, float]]) -> int:
        counts: dict[str, int] = defaultdict(int)
        for subjects in aggregated.values():
            for subject in subjects:
                counts[subject] += 1
        return sum(count > 1 for count in counts.values())

    @staticmethod
    def _hedges_g(first: np.ndarray, second: np.ndarray) -> float:
        degrees = len(first) + len(second) - 2
        pooled_variance = (
            (len(first) - 1) * np.var(first, ddof=1)
            + (len(second) - 1) * np.var(second, ddof=1)
        ) / degrees
        if pooled_variance <= 0:
            raise AnalysisExecutionError("Pooled outcome variance is zero")
        cohen_d = (np.mean(first) - np.mean(second)) / math.sqrt(pooled_variance)
        correction = 1 - 3 / (4 * (len(first) + len(second)) - 9)
        return float(cohen_d * correction)

    @staticmethod
    def _test_result(
        plan: AnalysisPlanContent,
        test_name: str,
        statistic_name: str,
        statistic: float,
        p_value: float,
        degrees_of_freedom: list[float],
        estimate_name: str,
        estimate: float,
        confidence_interval: list[float] | None,
        effect_size_name: str,
        effect_size: float,
    ) -> StatisticalTestResult:
        numbers = [statistic, p_value, estimate, effect_size, *degrees_of_freedom]
        if confidence_interval:
            numbers.extend(confidence_interval)
        if any(not math.isfinite(value) for value in numbers):
            raise AnalysisExecutionError("Statistical result contains a non-finite value")
        significant = p_value < plan.alpha
        conclusion = (
            f"在 α={plan.alpha:g} 下，"
            f"{'观察到统计学显著结果' if significant else '未观察到统计学显著结果'}"
            f"（p={p_value:.4g}，{effect_size_name}={effect_size:.3g}）。"
            "该结果描述当前数据，不应脱离实验设计、诊断和实际意义作因果解释。"
        )
        return StatisticalTestResult(
            test_name=test_name,
            statistic_name=statistic_name,
            statistic=statistic,
            p_value=p_value,
            degrees_of_freedom=degrees_of_freedom,
            estimate_name=estimate_name,
            estimate=estimate,
            confidence_level=0.95 if confidence_interval else None,
            confidence_interval=confidence_interval,
            effect_size_name=effect_size_name,
            effect_size=effect_size,
            significant=significant,
            conclusion=conclusion,
        )
