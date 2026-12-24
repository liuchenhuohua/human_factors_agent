"use client";

import { useState, type ReactNode } from "react";
import {
  preparationStatusLabel,
  reviewStatusLabel,
  type DataContract,
  type DataContractContent,
  type DataField,
  type EvidenceMatrixRow,
  type ExperimentDesignType,
  type ExperimentPlan,
  type ExperimentPlanContent,
  type PowerAnalysis,
  type PowerAnalysisRequest,
  type PowerTestType,
  type ReviewStatus,
  type StudyPreparation,
  type VariableRole,
} from "../../lib/types";
import {
  NumberListField,
  NumericNullableField,
  StringListField,
} from "../shared/FormFields";

export interface Stage3ExperimentPrepProps {
  readonly experimentPlan: ExperimentPlan | null;
  readonly matrix: EvidenceMatrixRow[];
  readonly preparation: StudyPreparation | null;
  readonly loading: boolean;
  readonly onReviewExperimentPlan: (
    content: ExperimentPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  readonly onRegenerateExperimentPlan: () => void;
  readonly onCalculatePower: (request: PowerAnalysisRequest) => void;
  readonly onReviewPower: (status: "approved" | "needs_revision", note: string) => void;
  readonly onGenerateContract: () => void;
  readonly onReviewContract: (
    content: DataContractContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  readonly onDownloadTemplate: () => void;
}

export function Stage3ExperimentPrep({
  experimentPlan,
  matrix,
  preparation,
  loading,
  onReviewExperimentPlan,
  onRegenerateExperimentPlan,
  onCalculatePower,
  onReviewPower,
  onGenerateContract,
  onReviewContract,
  onDownloadTemplate,
}: Stage3ExperimentPrepProps) {
  return (
    <div className="stage-content">
      {experimentPlan && (
        <ExperimentPlanEditor
          plan={experimentPlan}
          matrix={matrix}
          loading={loading}
          onReview={onReviewExperimentPlan}
          onRegenerate={onRegenerateExperimentPlan}
        />
      )}

      {experimentPlan?.status === "approved" && (
        <StudyPreparationPanel
          experimentPlan={experimentPlan}
          preparation={preparation}
          loading={loading}
          onCalculatePower={onCalculatePower}
          onReviewPower={onReviewPower}
          onGenerateContract={onGenerateContract}
          onReviewContract={onReviewContract}
          onDownloadTemplate={onDownloadTemplate}
        />
      )}
    </div>
  );
}

function ExperimentPlanEditor({
  plan,
  matrix,
  loading,
  onReview,
  onRegenerate,
}: {
  plan: ExperimentPlan;
  matrix: EvidenceMatrixRow[];
  loading: boolean;
  onReview: (
    content: ExperimentPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onRegenerate: () => void;
}) {
  const [content, setContent] = useState<ExperimentPlanContent>({
    title: plan.title,
    objective: plan.objective,
    design_type: plan.design_type,
    hypotheses: plan.hypotheses,
    conditions: plan.conditions,
    variables: plan.variables,
    participant_plan: plan.participant_plan,
    sample_size_planning: plan.sample_size_planning,
    randomization_plan: plan.randomization_plan,
    counterbalancing_plan: plan.counterbalancing_plan,
    procedure: plan.procedure,
    analysis_plan: plan.analysis_plan,
    ethics_and_safety: plan.ethics_and_safety,
    assumptions: plan.assumptions,
    uncertainties: plan.uncertainties,
    evidence_grounded_decisions: plan.evidence_grounded_decisions,
  });
  const [note, setNote] = useState(plan.reviewer_note ?? "");
  const approvalReady = content.design_type !== "undecided"
    && Boolean(content.sample_size_planning.effect_size_metric)
    && content.sample_size_planning.expected_effect_size !== null
    && content.sample_size_planning.alpha !== null
    && content.sample_size_planning.target_power !== null;

  if (plan.status === "stale") {
    return (
      <div className="stale-plan">
        <strong>实验方案已过期</strong>
        <p>上游证据综合已经变化。旧方案保留用于审计，但不能继续批准。</p>
        <button disabled={loading} onClick={onRegenerate}>根据最新证据重新生成</button>
      </div>
    );
  }

  return (
    <section className="experiment-editor">
      <div className="evidence-item-heading">
        <div>
          <span className="section-kicker">阶段 3 · 实验设计</span>
          <h3>证据驱动实验方案</h3>
          <small>{plan.generation.model ?? (plan.generation.generator === "human" ? "人工复核版本" : "本地保守草案")}</small>
        </div>
        <span className={`evidence-status ${plan.status}`}>
          {reviewStatusLabel(plan.status as ReviewStatus)}
        </span>
      </div>

      <label>
        方案标题
        <input
          value={content.title}
          onChange={(event) => setContent((current) => ({ ...current, title: event.target.value }))}
        />
      </label>
      <label>
        研究目标
        <textarea
          rows={4}
          value={content.objective}
          onChange={(event) => setContent((current) => ({ ...current, objective: event.target.value }))}
        />
      </label>
      <label>
        实验设计类型
        <select
          value={content.design_type}
          onChange={(event) => setContent((current) => ({
            ...current,
            design_type: event.target.value as ExperimentDesignType,
          }))}
        >
          <option value="undecided">待确定</option>
          <option value="within_subjects">组内设计</option>
          <option value="between_subjects">组间设计</option>
          <option value="mixed">混合设计</option>
          <option value="quasi_experimental">准实验设计</option>
        </select>
      </label>

      <ExperimentSection title="研究假设">
        {content.hypotheses.map((hypothesis, index) => (
          <div className="experiment-card" key={`hypothesis-${index}`}>
            <strong>假设 {index + 1}</strong>
            <label>
              备择假设
              <textarea
                rows={2}
                value={hypothesis.statement}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  hypotheses: current.hypotheses.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, statement: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <label>
              零假设
              <textarea
                rows={2}
                value={hypothesis.null_hypothesis}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  hypotheses: current.hypotheses.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, null_hypothesis: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <div className="field-grid">
              <label>
                方向
                <select
                  value={hypothesis.direction}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    hypotheses: current.hypotheses.map((item, itemIndex) =>
                      itemIndex === index
                        ? { ...item, direction: event.target.value as typeof item.direction }
                        : item
                    ),
                  }))}
                >
                  <option value="non_directional">非方向性</option>
                  <option value="increase">预期增加</option>
                  <option value="decrease">预期降低</option>
                </select>
              </label>
              <label>
                主要结局
                <input
                  value={hypothesis.primary_outcome}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    hypotheses: current.hypotheses.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, primary_outcome: event.target.value } : item
                    ),
                  }))}
                />
              </label>
            </div>
            <EvidenceReferencePicker
              matrix={matrix}
              selected={hypothesis.evidence_item_ids}
              onChange={(selected) => setContent((current) => ({
                ...current,
                hypotheses: current.hypotheses.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, evidence_item_ids: selected } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      <ExperimentSection title="实验条件">
        {content.conditions.map((condition, index) => (
          <div className="experiment-card compact-card" key={`condition-${index}`}>
            <input
              value={condition.name}
              onChange={(event) => setContent((current) => ({
                ...current,
                conditions: current.conditions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, name: event.target.value } : item
                ),
              }))}
            />
            <textarea
              rows={2}
              value={condition.description}
              onChange={(event) => setContent((current) => ({
                ...current,
                conditions: current.conditions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, description: event.target.value } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      <ExperimentSection title="变量与操作化">
        {content.variables.map((variable, index) => (
          <div className="experiment-card" key={`variable-${index}`}>
            <div className="field-grid">
              <label>
                变量名称
                <input
                  value={variable.name}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    variables: current.variables.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, name: event.target.value } : item
                    ),
                  }))}
                />
              </label>
              <label>
                变量角色
                <select
                  value={variable.role}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    variables: current.variables.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, role: event.target.value as VariableRole } : item
                    ),
                  }))}
                >
                  <option value="independent">自变量</option>
                  <option value="dependent">因变量</option>
                  <option value="control">控制变量</option>
                  <option value="covariate">协变量</option>
                  <option value="manipulation_check">操纵检验</option>
                </select>
              </label>
            </div>
            {([
              ["operational_definition", "操作化定义"],
              ["measurement_method", "测量或记录方法"],
              ["measurement_timing", "测量时点"],
            ] as const).map(([field, label]) => (
              <label key={field}>
                {label}
                <textarea
                  rows={2}
                  value={variable[field]}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    variables: current.variables.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, [field]: event.target.value } : item
                    ),
                  }))}
                />
              </label>
            ))}
            <EvidenceReferencePicker
              matrix={matrix}
              selected={variable.evidence_item_ids}
              onChange={(selected) => setContent((current) => ({
                ...current,
                variables: current.variables.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, evidence_item_ids: selected } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      <ExperimentSection title="被试与招募">
        <label>
          目标人群
          <input
            value={content.participant_plan.target_population}
            onChange={(event) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, target_population: event.target.value },
            }))}
          />
        </label>
        <div className="field-grid">
          <StringListField
            label="纳入标准"
            value={content.participant_plan.inclusion_criteria}
            onChange={(value) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, inclusion_criteria: value },
            }))}
          />
          <StringListField
            label="排除标准"
            value={content.participant_plan.exclusion_criteria}
            onChange={(value) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, exclusion_criteria: value },
            }))}
          />
        </div>
        <label>
          招募策略
          <textarea
            rows={2}
            value={content.participant_plan.recruitment_strategy}
            onChange={(event) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, recruitment_strategy: event.target.value },
            }))}
          />
        </label>
        <label>
          抽样方法
          <input
            value={content.participant_plan.sampling_method}
            onChange={(event) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, sampling_method: event.target.value },
            }))}
          />
        </label>
      </ExperimentSection>

      <ExperimentSection title="功效分析输入">
        <div className="power-warning">
          此处只记录计算输入，不会生成最终样本量。样本量将在确定性计算模块中产生。
        </div>
        <label>
          计划主要检验
          <input
            value={content.sample_size_planning.planned_primary_test}
            onChange={(event) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, planned_primary_test: event.target.value },
            }))}
          />
        </label>
        <div className="power-grid">
          <label>
            效应量指标
            <input
              value={content.sample_size_planning.effect_size_metric ?? ""}
              placeholder="例如 Cohen's dz"
              onChange={(event) => setContent((current) => ({
                ...current,
                sample_size_planning: { ...current.sample_size_planning, effect_size_metric: event.target.value || null },
              }))}
            />
          </label>
          <NumericNullableField
            label="预期效应量"
            value={content.sample_size_planning.expected_effect_size}
            onChange={(value) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, expected_effect_size: value },
            }))}
          />
          <NumericNullableField
            label="显著性水平 α"
            value={content.sample_size_planning.alpha}
            min={0.001}
            max={0.999}
            step={0.001}
            onChange={(value) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, alpha: value },
            }))}
          />
          <NumericNullableField
            label="目标检验效能"
            value={content.sample_size_planning.target_power}
            min={0.01}
            max={0.99}
            step={0.01}
            onChange={(value) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, target_power: value },
            }))}
          />
          <NumericNullableField
            label="预计脱落比例"
            value={content.sample_size_planning.attrition_allowance}
            min={0}
            max={0.99}
            step={0.01}
            onChange={(value) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, attrition_allowance: value },
            }))}
          />
        </div>
        <label>
          效应量依据
          <textarea
            rows={2}
            value={content.sample_size_planning.effect_size_basis}
            onChange={(event) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, effect_size_basis: event.target.value },
            }))}
          />
        </label>
        <small>{content.sample_size_planning.calculation_note}</small>
      </ExperimentSection>

      <ExperimentSection title="随机化与顺序控制">
        <label>
          随机化计划
          <textarea
            rows={3}
            value={content.randomization_plan}
            onChange={(event) => setContent((current) => ({ ...current, randomization_plan: event.target.value }))}
          />
        </label>
        <label>
          顺序平衡计划
          <textarea
            rows={3}
            value={content.counterbalancing_plan}
            onChange={(event) => setContent((current) => ({ ...current, counterbalancing_plan: event.target.value }))}
          />
        </label>
      </ExperimentSection>

      <ExperimentSection title="实验流程">
        {content.procedure.map((step, index) => (
          <div className="experiment-card procedure-card" key={`procedure-${step.order}`}>
            <span className="procedure-order">{step.order}</span>
            <label>
              步骤名称
              <input
                value={step.name}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  procedure: current.procedure.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, name: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <label>
              说明
              <textarea
                rows={2}
                value={step.description}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  procedure: current.procedure.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, description: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <NumericNullableField
              label="预计分钟数"
              value={step.duration_minutes}
              min={1}
              step={1}
              onChange={(value) => setContent((current) => ({
                ...current,
                procedure: current.procedure.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, duration_minutes: value } : item
                ),
              }))}
            />
            <StringListField
              label="采集数据"
              value={step.data_collected}
              onChange={(value) => setContent((current) => ({
                ...current,
                procedure: current.procedure.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, data_collected: value } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      <ExperimentSection title="统计分析计划">
        {content.analysis_plan.map((analysis, index) => (
          <div className="experiment-card" key={`analysis-${index}`}>
            <strong>对应假设 {analysis.hypothesis_index}</strong>
            <label>
              方法
              <textarea
                rows={2}
                value={analysis.method}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, method: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <label>
              结局
              <input
                value={analysis.outcome}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, outcome: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <StringListField
              label="预测变量"
              value={analysis.predictors}
              onChange={(value) => setContent((current) => ({
                ...current,
                analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, predictors: value } : item
                ),
              }))}
            />
            <StringListField
              label="需要检查的假设"
              value={analysis.assumptions_to_check}
              onChange={(value) => setContent((current) => ({
                ...current,
                analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, assumptions_to_check: value } : item
                ),
              }))}
            />
            {([
              ["missing_data_strategy", "缺失数据策略"],
              ["multiplicity_strategy", "多重比较策略"],
            ] as const).map(([field, label]) => (
              <label key={field}>
                {label}
                <textarea
                  rows={2}
                  value={analysis[field]}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, [field]: event.target.value } : item
                    ),
                  }))}
                />
              </label>
            ))}
          </div>
        ))}
      </ExperimentSection>

      <div className="field-grid">
        <StringListField
          label="伦理与安全"
          value={content.ethics_and_safety}
          onChange={(value) => setContent((current) => ({ ...current, ethics_and_safety: value }))}
        />
        <StringListField
          label="当前假设"
          value={content.assumptions}
          onChange={(value) => setContent((current) => ({ ...current, assumptions: value }))}
        />
      </div>
      <StringListField
        label="尚待确认的不确定性"
        value={content.uncertainties}
        onChange={(value) => setContent((current) => ({ ...current, uncertainties: value }))}
      />

      <ExperimentSection title="证据支持的设计决策">
        {content.evidence_grounded_decisions.map((decision, index) => (
          <div className="experiment-card" key={`decision-${index}`}>
            <textarea
              rows={2}
              value={decision.decision}
              onChange={(event) => setContent((current) => ({
                ...current,
                evidence_grounded_decisions: current.evidence_grounded_decisions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, decision: event.target.value } : item
                ),
              }))}
            />
            <textarea
              rows={2}
              value={decision.rationale}
              onChange={(event) => setContent((current) => ({
                ...current,
                evidence_grounded_decisions: current.evidence_grounded_decisions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, rationale: event.target.value } : item
                ),
              }))}
            />
            <EvidenceReferencePicker
              matrix={matrix}
              selected={decision.evidence_item_ids}
              onChange={(selected) => setContent((current) => ({
                ...current,
                evidence_grounded_decisions: current.evidence_grounded_decisions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, evidence_item_ids: selected } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      {!approvalReady && (
        <div className="approval-readiness">
          批准前必须确定设计类型，并填写效应量指标、预期效应量、α 和目标检验效能。
        </div>
      )}
      <label>
        实验方案复核备注
        <textarea rows={3} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="evidence-review-actions">
        <button
          title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3}
          onClick={() => onReview(content, "needs_revision", note)}
        >
          标记需修订
        </button>
        <button
          className="approve-evidence"
          disabled={loading || !approvalReady}
          onClick={() => onReview(content, "approved", note)}
        >
          批准实验方案
        </button>
      </div>
    </section>
  );
}

function ExperimentSection({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="experiment-section">
      <h4>{title}</h4>
      {children}
    </div>
  );
}

function EvidenceReferencePicker({
  matrix,
  selected,
  onChange,
}: {
  matrix: EvidenceMatrixRow[];
  selected: string[];
  onChange: (selected: string[]) => void;
}) {
  return (
    <div className="evidence-reference-picker">
      <span>证据引用</span>
      {matrix.map((row) => {
        const checked = selected.includes(row.evidence_item_id);
        return (
          <label key={row.evidence_item_id}>
            <input
              type="checkbox"
              checked={checked}
              onChange={() => onChange(
                checked
                  ? selected.filter((id) => id !== row.evidence_item_id)
                  : [...selected, row.evidence_item_id],
              )}
            />
            {row.citation}
          </label>
        );
      })}
    </div>
  );
}


function StudyPreparationPanel({
  experimentPlan,
  preparation,
  loading,
  onCalculatePower,
  onReviewPower,
  onGenerateContract,
  onReviewContract,
  onDownloadTemplate,
}: {
  experimentPlan: ExperimentPlan;
  preparation: StudyPreparation | null;
  loading: boolean;
  onCalculatePower: (request: PowerAnalysisRequest) => void;
  onReviewPower: (status: "approved" | "needs_revision", note: string) => void;
  onGenerateContract: () => void;
  onReviewContract: (
    content: DataContractContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onDownloadTemplate: () => void;
}) {
  const defaultTest: PowerTestType = experimentPlan.design_type === "within_subjects"
    ? "paired_t"
    : "independent_t";
  const [request, setRequest] = useState<PowerAnalysisRequest>({
    test_type: preparation?.power_analysis?.request.test_type ?? defaultTest,
    effect_size: preparation?.power_analysis?.request.effect_size
      ?? experimentPlan.sample_size_planning.expected_effect_size
      ?? 0.5,
    alpha: preparation?.power_analysis?.request.alpha
      ?? experimentPlan.sample_size_planning.alpha
      ?? 0.05,
    target_power: preparation?.power_analysis?.request.target_power
      ?? experimentPlan.sample_size_planning.target_power
      ?? 0.8,
    alternative: preparation?.power_analysis?.request.alternative ?? "two-sided",
    groups: preparation?.power_analysis?.request.groups
      ?? Math.max(2, experimentPlan.conditions.length),
    allocation_ratio: preparation?.power_analysis?.request.allocation_ratio ?? 1,
    attrition_rate: preparation?.power_analysis?.request.attrition_rate
      ?? experimentPlan.sample_size_planning.attrition_allowance
      ?? 0,
    sensitivity_effect_sizes: preparation?.power_analysis?.request.sensitivity_effect_sizes
      ?? [0.3, 0.5, 0.7],
    sensitivity_powers: preparation?.power_analysis?.request.sensitivity_powers
      ?? [0.8, 0.9],
  });
  const [powerNote, setPowerNote] = useState(
    preparation?.power_analysis?.reviewer_note ?? "",
  );

  return (
    <section className="preparation-panel">
      <div className="evidence-item-heading">
        <div>
          <span className="section-kicker">研究执行准备</span>
          <h3>确定性功效分析与数据契约</h3>
        </div>
      </div>

      <div className="preparation-section">
        <h4>功效分析参数</h4>
        <div className="power-grid">
          <label>
            统计检验
            <select
              value={request.test_type}
              onChange={(event) => setRequest((current) => ({
                ...current,
                test_type: event.target.value as PowerTestType,
                groups: event.target.value === "one_way_anova" ? Math.max(3, current.groups) : 2,
                allocation_ratio: 1,
                alternative: event.target.value === "one_way_anova" ? "two-sided" : current.alternative,
              }))}
            >
              <option value="independent_t">独立样本 t 检验</option>
              <option value="paired_t">配对样本 t 检验</option>
              <option value="one_way_anova">平衡单因素 ANOVA</option>
              <option value="correlation">相关分析（Fisher z 近似）</option>
            </select>
          </label>
          <label>
            效应量
            <input
              type="number"
              min={0.001}
              max={request.test_type === "correlation" ? 0.999 : undefined}
              step={0.01}
              value={request.effect_size}
              onChange={(event) => setRequest((current) => ({
                ...current,
                effect_size: Number(event.target.value),
              }))}
            />
          </label>
          <label>
            α
            <input
              type="number"
              min={0.001}
              max={0.999}
              step={0.001}
              value={request.alpha}
              onChange={(event) => setRequest((current) => ({ ...current, alpha: Number(event.target.value) }))}
            />
          </label>
          <label>
            目标效能
            <input
              type="number"
              min={0.01}
              max={0.99}
              step={0.01}
              value={request.target_power}
              onChange={(event) => setRequest((current) => ({ ...current, target_power: Number(event.target.value) }))}
            />
          </label>
          <label>
            检验方向
            <select
              value={request.alternative}
              disabled={request.test_type === "one_way_anova"}
              onChange={(event) => setRequest((current) => ({
                ...current,
                alternative: event.target.value as PowerAnalysisRequest["alternative"],
              }))}
            >
              <option value="two-sided">双侧</option>
              <option value="larger">单侧：较大</option>
              <option value="smaller">单侧：较小</option>
            </select>
          </label>
          <label>
            组数
            <input
              type="number"
              min={2}
              max={12}
              disabled={request.test_type !== "one_way_anova"}
              value={request.groups}
              onChange={(event) => setRequest((current) => ({ ...current, groups: Number(event.target.value) }))}
            />
          </label>
          <label>
            组间分配比
            <input
              type="number"
              min={0.1}
              max={10}
              step={0.1}
              disabled={request.test_type !== "independent_t"}
              value={request.allocation_ratio}
              onChange={(event) => setRequest((current) => ({ ...current, allocation_ratio: Number(event.target.value) }))}
            />
          </label>
          <label>
            预计脱落率
            <input
              type="number"
              min={0}
              max={0.99}
              step={0.01}
              value={request.attrition_rate}
              onChange={(event) => setRequest((current) => ({ ...current, attrition_rate: Number(event.target.value) }))}
            />
          </label>
        </div>
        <div className="field-grid">
          <NumberListField
            label="敏感性效应量"
            value={request.sensitivity_effect_sizes}
            onChange={(value) => setRequest((current) => ({ ...current, sensitivity_effect_sizes: value }))}
          />
          <NumberListField
            label="敏感性目标效能"
            value={request.sensitivity_powers}
            onChange={(value) => setRequest((current) => ({ ...current, sensitivity_powers: value }))}
          />
        </div>
        <button
          className="primary-button compact"
          disabled={loading || request.effect_size <= 0}
          onClick={() => onCalculatePower(request)}
        >
          {preparation?.power_analysis ? "重新计算" : "计算所需样本量"}
        </button>
      </div>

      {preparation?.power_analysis && (
        <PowerAnalysisResult
          analysis={preparation.power_analysis}
          loading={loading}
          note={powerNote}
          onNote={setPowerNote}
          onReview={onReviewPower}
        />
      )}

      <div className="preparation-section">
        <div className="section-action-heading">
          <div>
            <h4>数据契约</h4>
            <p>定义每列的数据类型、编码、范围、敏感性和采集来源。</p>
          </div>
          {!preparation?.data_contract && (
            <button disabled={loading} onClick={onGenerateContract}>生成数据字典</button>
          )}
        </div>
        {preparation?.data_contract && (
          <DataContractEditor
            contract={preparation.data_contract}
            loading={loading}
            onReview={onReviewContract}
            onDownload={onDownloadTemplate}
          />
        )}
      </div>
    </section>
  );
}

function PowerAnalysisResult({
  analysis,
  loading,
  note,
  onNote,
  onReview,
}: {
  analysis: PowerAnalysis;
  loading: boolean;
  note: string;
  onNote: (value: string) => void;
  onReview: (status: "approved" | "needs_revision", note: string) => void;
}) {
  const primary = analysis.primary_result;
  return (
    <div className="preparation-section power-results">
      <div className="evidence-item-heading">
        <div>
          <h4>功效分析结果</h4>
          <small>{analysis.method}</small>
        </div>
        <span className={`evidence-status ${analysis.status}`}>
          {preparationStatusLabel(analysis.status)}
        </span>
      </div>
      {analysis.status === "stale" && <div className="approval-readiness">实验方案已变化，请重新计算。</div>}
      <div className="power-result-summary">
        <div><span>原始总样本量</span><strong>{primary.nominal_total_n}</strong></div>
        <div><span>脱落调整后</span><strong>{primary.adjusted_total_n}</strong></div>
        <div><span>原始分组</span><strong>{primary.nominal_per_group.join(" / ")}</strong></div>
        <div><span>调整后分组</span><strong>{primary.adjusted_per_group.join(" / ")}</strong></div>
      </div>
      <div className="matrix-scroll">
        <table className="sensitivity-table">
          <thead><tr><th>效应量</th><th>目标效能</th><th>原始 N</th><th>调整后 N</th><th>调整后分组</th></tr></thead>
          <tbody>
            {[primary, ...analysis.sensitivity_results].map((scenario, index) => (
              <tr key={`${scenario.effect_size}-${scenario.target_power}-${index}`}>
                <td>{scenario.effect_size.toFixed(3)}</td>
                <td>{scenario.target_power.toFixed(2)}</td>
                <td>{scenario.nominal_total_n}</td>
                <td>{scenario.adjusted_total_n}</td>
                <td>{scenario.adjusted_per_group.join(" / ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="package-versions">
        {Object.entries(analysis.package_versions).map(([name, version]) => (
          <span key={name}>{name} {version}</span>
        ))}
      </div>
      <label>
        复核备注
        <textarea rows={2} value={note} onChange={(event) => onNote(event.target.value)} />
      </label>
      <div className="evidence-review-actions">
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3} onClick={() => onReview("needs_revision", note)}>
          标记需修订
        </button>
        <button className="approve-evidence" disabled={loading || analysis.status === "stale"} onClick={() => onReview("approved", note)}>
          批准功效分析
        </button>
      </div>
    </div>
  );
}

function DataContractEditor({
  contract,
  loading,
  onReview,
  onDownload,
}: {
  contract: DataContract;
  loading: boolean;
  onReview: (
    content: DataContractContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onDownload: () => void;
}) {
  const [content, setContent] = useState<DataContractContent>({
    row_grain: contract.row_grain,
    primary_key_fields: contract.primary_key_fields,
    fields: contract.fields,
    collection_notes: contract.collection_notes,
  });
  const [note, setNote] = useState(contract.reviewer_note ?? "");
  return (
    <div className="data-contract-editor">
      <div className="evidence-item-heading">
        <span className={`evidence-status ${contract.status}`}>
          {preparationStatusLabel(contract.status)}
        </span>
      </div>
      {contract.status === "stale" && <div className="approval-readiness">实验方案已变化，请重新生成数据契约。</div>}
      <label>
        每行数据代表什么
        <textarea
          rows={2}
          value={content.row_grain}
          onChange={(event) => setContent((current) => ({ ...current, row_grain: event.target.value }))}
        />
      </label>
      <StringListField
        label="联合主键字段"
        value={content.primary_key_fields}
        onChange={(value) => setContent((current) => ({ ...current, primary_key_fields: value }))}
      />
      <div className="data-field-list">
        {content.fields.map((field, index) => (
          <div className="data-field-card" key={`${field.key}-${index}`}>
            <div className="field-grid">
              <label>
                字段名
                <input
                  value={field.key}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, key: event.target.value } : item),
                  }))}
                />
              </label>
              <label>
                中文标签
                <input
                  value={field.label}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, label: event.target.value } : item),
                  }))}
                />
              </label>
            </div>
            <div className="field-grid">
              <label>
                数据类型
                <select
                  value={field.data_type}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, data_type: event.target.value as DataField["data_type"] } : item),
                  }))}
                >
                  <option value="string">文本</option>
                  <option value="integer">整数</option>
                  <option value="float">数值</option>
                  <option value="category">分类</option>
                  <option value="boolean">布尔</option>
                  <option value="datetime">日期时间</option>
                </select>
              </label>
              <label>
                单位
                <input
                  value={field.unit ?? ""}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, unit: event.target.value || null } : item),
                  }))}
                />
              </label>
            </div>
            <div className="field-flags">
              <label><input type="checkbox" checked={field.required} onChange={(event) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, required: event.target.checked } : item) }))} />必填</label>
              <label><input type="checkbox" checked={field.sensitive} onChange={(event) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, sensitive: event.target.checked } : item) }))} />敏感字段</label>
            </div>
            <div className="field-grid">
              <StringListField
                label="分类编码"
                value={field.categories}
                onChange={(value) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, categories: value } : item) }))}
              />
              <StringListField
                label="缺失值编码"
                value={field.missing_values}
                onChange={(value) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, missing_values: value } : item) }))}
              />
            </div>
            <label>
              测量时点
              <input value={field.measurement_timing} onChange={(event) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, measurement_timing: event.target.value } : item) }))} />
            </label>
            <label>
              数据来源
              <textarea rows={2} value={field.source} onChange={(event) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, source: event.target.value } : item) }))} />
            </label>
            <StringListField
              label="校验规则"
              value={field.validation_rules}
              onChange={(value) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, validation_rules: value } : item) }))}
            />
          </div>
        ))}
      </div>
      <StringListField
        label="采集说明"
        value={content.collection_notes}
        onChange={(value) => setContent((current) => ({ ...current, collection_notes: value }))}
      />
      <label>
        复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="evidence-review-actions contract-actions">
        {contract.status === "approved" && (
          <button className="download-template" disabled={loading} onClick={onDownload}>下载 CSV 模板</button>
        )}
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3} onClick={() => onReview(content, "needs_revision", note)}>标记需修订</button>
        <button className="approve-evidence" disabled={loading || contract.status === "stale"} onClick={() => onReview(content, "approved", note)}>批准数据契约</button>
      </div>
    </div>
  );
}

