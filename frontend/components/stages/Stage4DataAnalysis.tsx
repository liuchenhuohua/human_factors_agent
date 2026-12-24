"use client";

import { useState } from "react";
import {
  analysisStatusLabel,
  datasetStatusLabel,
  formatPValue,
  formatStatistic,
  type AnalysisPlanContent,
  type AnalysisResult,
  type AnalysisTestType,
  type AnalysisWorkspace,
  type DataContract,
  type DatasetRegistry,
  type DatasetVersion,
  type StatisticalAnalysisPlan,
  type StudyPreparation,
} from "../../lib/types";
import { StringListField } from "../shared/FormFields";

export interface Stage4DataAnalysisProps {
  readonly preparation: StudyPreparation | null;
  readonly datasetRegistry: DatasetRegistry | null;
  readonly analysisWorkspace: AnalysisWorkspace | null;
  readonly loading: boolean;
  readonly onUploadDataset: (file: File) => void;
  readonly onReviewDataset: (
    datasetId: string,
    status: "analysis_ready" | "needs_revision",
    note: string,
  ) => void;
  readonly onDownloadDataset: (dataset: DatasetVersion) => void;
  readonly onGenerateAnalysisPlan: () => void;
  readonly onReviewAnalysisPlan: (
    content: AnalysisPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  readonly onExecuteAnalysis: () => void;
  readonly onReviewAnalysisResult: (
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
}

export function Stage4DataAnalysis({
  preparation,
  datasetRegistry,
  analysisWorkspace,
  loading,
  onUploadDataset,
  onReviewDataset,
  onDownloadDataset,
  onGenerateAnalysisPlan,
  onReviewAnalysisPlan,
  onExecuteAnalysis,
  onReviewAnalysisResult,
}: Stage4DataAnalysisProps) {
  return (
    <div className="stage-content">
      {preparation?.data_contract?.status === "approved" && (
        <DatasetPanel
          registry={datasetRegistry}
          loading={loading}
          onUpload={onUploadDataset}
          onReview={onReviewDataset}
          onDownload={onDownloadDataset}
        />
      )}

      {datasetRegistry?.active_dataset_id && preparation?.data_contract && (
        <AnalysisPanel
          workspace={analysisWorkspace}
          contract={preparation.data_contract}
          loading={loading}
          onGenerate={onGenerateAnalysisPlan}
          onReviewPlan={onReviewAnalysisPlan}
          onExecute={onExecuteAnalysis}
          onReviewResult={onReviewAnalysisResult}
        />
      )}
    </div>
  );
}

function DatasetPanel({
  registry,
  loading,
  onUpload,
  onReview,
  onDownload,
}: {
  registry: DatasetRegistry | null;
  loading: boolean;
  onUpload: (file: File) => void;
  onReview: (
    datasetId: string,
    status: "analysis_ready" | "needs_revision",
    note: string,
  ) => void;
  onDownload: (dataset: DatasetVersion) => void;
}) {
  const datasets = [...(registry?.datasets ?? [])].reverse();
  return (
    <section className="dataset-panel">
      <div className="section-action-heading">
        <div>
          <span className="section-kicker">数据接入与质量控制</span>
          <h3>不可变数据集版本</h3>
          <p>每次上传都会保留原始文件并产生独立版本，校验不会修改数据。</p>
        </div>
        <label className={`dataset-upload ${loading ? "disabled" : ""}`}>
          上传 CSV
          <input
            type="file"
            accept=".csv,text/csv"
            disabled={loading}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) onUpload(file);
              event.target.value = "";
            }}
          />
        </label>
      </div>
      {!datasets.length && (
        <div className="dataset-empty">
          <strong>尚未上传数据</strong>
          <p>先下载数据模板并完成采集，再上传 UTF-8 CSV 进行确定性校验。</p>
        </div>
      )}
      <div className="dataset-list">
        {datasets.map((dataset) => (
          <DatasetVersionCard
            key={dataset.id}
            dataset={dataset}
            active={registry?.active_dataset_id === dataset.id}
            loading={loading}
            onReview={onReview}
            onDownload={onDownload}
          />
        ))}
      </div>
    </section>
  );
}

function DatasetVersionCard({
  dataset,
  active,
  loading,
  onReview,
  onDownload,
}: {
  dataset: DatasetVersion;
  active: boolean;
  loading: boolean;
  onReview: (
    datasetId: string,
    status: "analysis_ready" | "needs_revision",
    note: string,
  ) => void;
  onDownload: (dataset: DatasetVersion) => void;
}) {
  const [note, setNote] = useState(dataset.reviewer_note ?? "");
  const report = dataset.quality_report;
  return (
    <article className={`dataset-version ${active ? "active" : ""}`}>
      <div className="dataset-version-heading">
        <div>
          <div className="dataset-version-title">
            <strong>版本 {dataset.version} · {dataset.filename}</strong>
            {active && <span className="active-dataset">当前分析版本</span>}
          </div>
          <small>
            {(dataset.byte_size / 1024).toFixed(1)} KB · SHA-256 {dataset.sha256.slice(0, 12)}… · {report.validator_version}
          </small>
        </div>
        <span className={`dataset-status ${dataset.status}`}>
          {datasetStatusLabel(dataset.status)}
        </span>
      </div>
      {dataset.status === "stale" && (
        <div className="approval-readiness">数据契约已变化；该版本仍可追溯，但不能进入新的统计分析。</div>
      )}
      <div className="quality-summary">
        <div><span>数据行</span><strong>{report.row_count}</strong></div>
        <div><span>字段</span><strong>{report.column_count}</strong></div>
        <div className={report.error_count ? "quality-error" : ""}><span>错误</span><strong>{report.error_count}</strong></div>
        <div className={report.warning_count ? "quality-warning" : ""}><span>警告</span><strong>{report.warning_count}</strong></div>
      </div>
      <div className="quality-issues">
        <h4>质量问题</h4>
        {!report.issues.length && <p className="quality-clear">未发现契约或数据错误。</p>}
        {report.issues.map((issue) => (
          <div className={`quality-issue ${issue.severity}`} key={`${issue.code}-${issue.field_key ?? "all"}-${issue.message}`}>
            <span>{issue.severity === "error" ? "错误" : "警告"}</span>
            <div>
              <strong>{issue.field_key ? `${issue.field_key}：` : ""}{issue.message}</strong>
              <small>
                {issue.occurrence_count} 处
                {issue.row_numbers.length ? ` · CSV 行 ${issue.row_numbers.join(", ")}` : ""}
              </small>
            </div>
          </div>
        ))}
      </div>
      <div className="matrix-scroll">
        <table className="quality-table">
          <thead>
            <tr><th>字段</th><th>缺失数</th><th>缺失率</th><th>无效值</th><th>不同值</th></tr>
          </thead>
          <tbody>
            {report.field_summaries.map((field) => (
              <tr key={field.field_key}>
                <td>{field.field_key}</td>
                <td>{field.missing_count}</td>
                <td>{(field.missing_rate * 100).toFixed(1)}%</td>
                <td>{field.invalid_count}</td>
                <td>{field.distinct_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <label>
        数据复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="dataset-actions">
        <button onClick={() => onDownload(dataset)} disabled={loading}>下载原始数据</button>
        <button
          title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3 || dataset.status === "stale"}
          onClick={() => onReview(dataset.id, "needs_revision", note)}
        >
          标记需修订
        </button>
        <button
          className="approve-dataset"
          disabled={loading || !report.valid_for_analysis || dataset.status === "stale"}
          onClick={() => onReview(dataset.id, "analysis_ready", note)}
        >
          批准进入分析
        </button>
      </div>
    </article>
  );
}


function AnalysisPanel({
  workspace,
  contract,
  loading,
  onGenerate,
  onReviewPlan,
  onExecute,
  onReviewResult,
}: {
  workspace: AnalysisWorkspace | null;
  contract: DataContract;
  loading: boolean;
  onGenerate: () => void;
  onReviewPlan: (
    content: AnalysisPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onExecute: () => void;
  onReviewResult: (status: "approved" | "needs_revision", note: string) => void;
}) {
  return (
    <section className="analysis-panel">
      <div className="section-action-heading">
        <div>
          <span className="section-kicker">确定性统计执行</span>
          <h3>分析计划与统计结果</h3>
          <p>统计数值由版本化代码计算；计划和结果分别需要人工复核。</p>
        </div>
        {(!workspace?.plan
          || workspace.plan.status === "stale"
          || workspace.plan.status === "needs_revision") && (
          <button disabled={loading} onClick={onGenerate}>
            {workspace?.plan ? "重新生成分析计划" : "生成分析计划"}
          </button>
        )}
      </div>
      {!workspace?.plan && (
        <div className="dataset-empty">
          <strong>分析就绪数据集已锁定</strong>
          <p>下一步将把实验假设、功效分析参数和数据字段映射为可执行计划。</p>
        </div>
      )}
      {workspace?.plan && (
        <AnalysisPlanEditor
          key={workspace.plan.id}
          plan={workspace.plan}
          contract={contract}
          loading={loading}
          onReview={onReviewPlan}
          onExecute={onExecute}
        />
      )}
      {workspace?.result && (
        <AnalysisResultPanel
          result={workspace.result}
          loading={loading}
          onReview={onReviewResult}
        />
      )}
    </section>
  );
}

function AnalysisPlanEditor({
  plan,
  contract,
  loading,
  onReview,
  onExecute,
}: {
  plan: StatisticalAnalysisPlan;
  contract: DataContract;
  loading: boolean;
  onReview: (
    content: AnalysisPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onExecute: () => void;
}) {
  const [content, setContent] = useState<AnalysisPlanContent>({
    test_type: plan.test_type,
    outcome_field: plan.outcome_field,
    group_field: plan.group_field,
    subject_field: plan.subject_field,
    predictor_field: plan.predictor_field,
    group_values: plan.group_values,
    alpha: plan.alpha,
    alternative: plan.alternative,
    aggregation: plan.aggregation,
    rationale: plan.rationale,
    assumptions_to_check: plan.assumptions_to_check,
    missing_data_strategy: plan.missing_data_strategy,
    multiplicity_strategy: plan.multiplicity_strategy,
  });
  const [note, setNote] = useState(plan.reviewer_note ?? "");
  const numericFields = contract.fields.filter((field) => ["integer", "float"].includes(field.data_type));
  const categoryFields = contract.fields.filter((field) => field.data_type === "category");
  const isCorrelation = content.test_type === "pearson_correlation";
  return (
    <div className="analysis-plan-card">
      <div className="dataset-version-heading">
        <div>
          <h4>统计分析计划</h4>
          <small>执行前请核对分析单位、字段映射、检验方向和缺失数据策略。</small>
        </div>
        <span className={`analysis-status ${plan.status}`}>{analysisStatusLabel(plan.status)}</span>
      </div>
      {plan.status === "stale" && <div className="approval-readiness">实验、契约或活动数据集已变化，请重新生成计划。</div>}
      <div className="power-grid">
        <label>
          统计检验
          <select
            value={content.test_type}
            onChange={(event) => {
              const testType = event.target.value as AnalysisTestType;
              const correlation = testType === "pearson_correlation";
              setContent((current) => ({
                ...current,
                test_type: testType,
                group_field: correlation ? null : current.group_field ?? categoryFields[0]?.key ?? null,
                group_values: correlation ? [] : current.group_values,
                predictor_field: correlation ? current.predictor_field ?? numericFields.find((field) => field.key !== current.outcome_field)?.key ?? null : null,
                aggregation: correlation ? "subject_mean" : "subject_condition_mean",
                alternative: testType === "one_way_anova" ? "two-sided" : current.alternative,
              }));
            }}
          >
            <option value="welch_t">Welch 独立样本 t</option>
            <option value="paired_t">配对样本 t</option>
            <option value="one_way_anova">单因素 ANOVA</option>
            <option value="pearson_correlation">Pearson 相关</option>
          </select>
        </label>
        <label>
          结局字段
          <select value={content.outcome_field} onChange={(event) => setContent((current) => ({ ...current, outcome_field: event.target.value }))}>
            {numericFields.map((field) => <option value={field.key} key={field.key}>{field.key} · {field.label}</option>)}
          </select>
        </label>
        <label>
          参与者字段
          <select value={content.subject_field} onChange={(event) => setContent((current) => ({ ...current, subject_field: event.target.value }))}>
            {contract.fields.map((field) => <option value={field.key} key={field.key}>{field.key} · {field.label}</option>)}
          </select>
        </label>
        {!isCorrelation && (
          <label>
            分组字段
            <select value={content.group_field ?? ""} onChange={(event) => setContent((current) => ({ ...current, group_field: event.target.value }))}>
              {categoryFields.map((field) => <option value={field.key} key={field.key}>{field.key} · {field.label}</option>)}
            </select>
          </label>
        )}
        {isCorrelation && (
          <label>
            预测字段
            <select value={content.predictor_field ?? ""} onChange={(event) => setContent((current) => ({ ...current, predictor_field: event.target.value }))}>
              {numericFields.filter((field) => field.key !== content.outcome_field).map((field) => <option value={field.key} key={field.key}>{field.key} · {field.label}</option>)}
            </select>
          </label>
        )}
        <label>
          α
          <input type="number" min={0.001} max={0.2} step={0.001} value={content.alpha} onChange={(event) => setContent((current) => ({ ...current, alpha: Number(event.target.value) }))} />
        </label>
        <label>
          检验方向
          <select disabled={content.test_type === "one_way_anova"} value={content.alternative} onChange={(event) => setContent((current) => ({ ...current, alternative: event.target.value as AnalysisPlanContent["alternative"] }))}>
            <option value="two-sided">双侧</option>
            <option value="less">较小</option>
            <option value="greater">较大</option>
          </select>
        </label>
      </div>
      {!isCorrelation && (
        <StringListField label="纳入组别" value={content.group_values} onChange={(value) => setContent((current) => ({ ...current, group_values: value }))} />
      )}
      <label>
        分析单位与聚合
        <select value={content.aggregation} onChange={(event) => setContent((current) => ({ ...current, aggregation: event.target.value as AnalysisPlanContent["aggregation"] }))}>
          <option value="subject_condition_mean">按参与者 × 条件聚合均值</option>
          <option value="subject_mean">按参与者聚合均值</option>
        </select>
      </label>
      <label>
        选择依据
        <textarea rows={3} value={content.rationale} onChange={(event) => setContent((current) => ({ ...current, rationale: event.target.value }))} />
      </label>
      <StringListField label="需检查的假设" value={content.assumptions_to_check} onChange={(value) => setContent((current) => ({ ...current, assumptions_to_check: value }))} />
      <div className="field-grid">
        <label>
          缺失数据策略
          <select value={content.missing_data_strategy} onChange={(event) => setContent((current) => ({ ...current, missing_data_strategy: event.target.value as AnalysisPlanContent["missing_data_strategy"] }))}>
            <option value="complete_case">完整案例分析</option>
          </select>
        </label>
        <label>
          多重比较策略
          <textarea rows={2} value={content.multiplicity_strategy} onChange={(event) => setContent((current) => ({ ...current, multiplicity_strategy: event.target.value }))} />
        </label>
      </div>
      <label>
        计划复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="analysis-actions">
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3 || plan.status === "stale"} onClick={() => onReview(content, "needs_revision", note)}>标记需修订</button>
        <button className="approve-analysis" disabled={loading || plan.status === "stale"} onClick={() => onReview(content, "approved", note)}>批准分析计划</button>
        {plan.status === "approved" && <button className="run-analysis" disabled={loading} onClick={onExecute}>运行确定性分析</button>}
      </div>
    </div>
  );
}

function AnalysisResultPanel({
  result,
  loading,
  onReview,
}: {
  result: AnalysisResult;
  loading: boolean;
  onReview: (status: "approved" | "needs_revision", note: string) => void;
}) {
  const [note, setNote] = useState(result.reviewer_note ?? "");
  const test = result.test_result;
  return (
    <div className="analysis-result-card">
      <div className="dataset-version-heading">
        <div>
          <h4>统计结果</h4>
          <small>{result.analysis_code_version} · {Object.entries(result.package_versions).map(([name, version]) => `${name} ${version}`).join(" · ")}</small>
        </div>
        <span className={`analysis-status ${result.status}`}>{analysisStatusLabel(result.status)}</span>
      </div>
      {result.status === "stale" && <div className="approval-readiness">分析来源已经变化，请使用新计划重新运行。</div>}
      <div className="analysis-headline">
        <div><span>检验</span><strong>{test.test_name}</strong></div>
        <div><span>{test.statistic_name}</span><strong>{formatStatistic(test.statistic)}</strong></div>
        <div><span>p 值</span><strong>{formatPValue(test.p_value)}</strong></div>
        <div><span>{test.effect_size_name}</span><strong>{formatStatistic(test.effect_size)}</strong></div>
      </div>
      <p className={`analysis-conclusion ${test.significant ? "significant" : ""}`}>{test.conclusion}</p>
      <div className="matrix-scroll">
        <table className="quality-table">
          <thead><tr><th>组别/变量</th><th>N</th><th>均值</th><th>标准差</th><th>中位数</th><th>范围</th></tr></thead>
          <tbody>
            {result.descriptives.map((item) => (
              <tr key={item.group}>
                <td>{item.group}</td><td>{item.n}</td><td>{formatStatistic(item.mean)}</td>
                <td>{item.standard_deviation === null ? "—" : formatStatistic(item.standard_deviation)}</td>
                <td>{formatStatistic(item.median)}</td><td>{formatStatistic(item.minimum)} – {formatStatistic(item.maximum)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="diagnostic-list">
        <h4>假设与数据诊断</h4>
        {result.diagnostics.map((diagnostic) => (
          <div className={`diagnostic ${diagnostic.passed === false ? "concern" : diagnostic.passed === true ? "passed" : "unknown"}`} key={diagnostic.name}>
            <strong>{diagnostic.name}</strong>
            <span>{diagnostic.interpretation}</span>
            <small>
              {diagnostic.statistic === null ? "" : `统计量 ${formatStatistic(diagnostic.statistic)}`}
              {diagnostic.p_value === null ? "" : ` · p=${formatPValue(diagnostic.p_value)}`}
            </small>
          </div>
        ))}
      </div>
      <div className="analysis-provenance">
        读取 {result.rows_read} 行，分析 {result.observations_analyzed} 个参与者级观测；
        {test.confidence_interval ? ` ${Math.round((test.confidence_level ?? 0.95) * 100)}% CI ${test.confidence_interval.map(formatStatistic).join(" 至 ")}` : " 当前检验不提供区间估计"}。
      </div>
      <label>
        结果复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="analysis-actions">
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3 || result.status === "stale"} onClick={() => onReview("needs_revision", note)}>标记需修订</button>
        <button className="approve-analysis" disabled={loading || result.status === "stale"} onClick={() => onReview("approved", note)}>批准统计结果</button>
      </div>
    </div>
  );
}

