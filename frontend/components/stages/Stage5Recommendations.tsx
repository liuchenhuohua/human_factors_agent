"use client";

import { useState } from "react";
import {
  recommendationPriorityLabel,
  recommendationStatusLabel,
  type HumanFactorsConclusion,
  type HumanFactorsRecommendation,
  type RecommendationReport,
  type RecommendationReportContent,
} from "../../lib/types";
import { ConfidenceSelect, StringListField } from "../shared/FormFields";
import { ApprovalGateBar } from "../shell/ApprovalGateBar";

export interface Stage5RecommendationsProps {
  readonly report: RecommendationReport | null;
  readonly loading: boolean;
  readonly exporting: boolean;
  readonly onGenerate: () => void;
  readonly onReview: (
    content: RecommendationReportContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  readonly onExport: (format: "docx" | "pdf" | "json") => void;
}

export function Stage5Recommendations({
  report,
  loading,
  exporting,
  onGenerate,
  onReview,
  onExport,
}: Stage5RecommendationsProps) {
  return (
    <div className="stage-content">
      {report?.status === "approved" && (
        <ApprovalGateBar
          tone="sage"
          title="Stage 05 · 人因建议已批准并可导出决策包"
          subtitle="全部建议已绑定文献证据与统计结果；若上游阶段被重开，本页将自动标记为已过期并提示重生成。"
          actions={
            <button
              type="button"
              className="secondary-button inline-btn"
              disabled={loading}
              onClick={onGenerate}
            >
              重新生成建议
            </button>
          }
        />
      )}

      {report?.status === "stale" && (
        <ApprovalGateBar
          tone="rust"
          title="上游分析结果已变更，当前人因建议已过期"
          subtitle="请基于最新已批准的统计结果重新生成人因建议，再导出研究决策包。"
          actions={
            <button
              type="button"
              className="primary-button compact"
              disabled={loading}
              onClick={onGenerate}
            >
              重新生成建议
            </button>
          }
        />
      )}

      <RecommendationPanel
        report={report}
        loading={loading}
        onGenerate={onGenerate}
        onReview={onReview}
      />

      {report?.status === "approved" && (
        <section className="decision-package" aria-label="导出研究决策包">
          <div>
            <h3>导出研究决策包</h3>
            <p>导出清单：问题框架 + DOI 文献表 + 实验协议 + 数据版本与统计结果 + 建议证据链与审计清单。</p>
          </div>
          <div className="decision-package-actions">
            <button
              type="button"
              className="primary-button compact"
              disabled={exporting}
              onClick={() => onExport("docx")}
            >
              {exporting ? "导出中…" : "DOCX 报告"}
            </button>
            <button
              type="button"
              className="secondary-button inline-btn"
              disabled={exporting}
              onClick={() => onExport("pdf")}
            >
              PDF 报告
            </button>
            <button
              type="button"
              className="secondary-button inline-btn"
              disabled={exporting}
              onClick={() => onExport("json")}
            >
              审计 JSON
            </button>
          </div>
        </section>
      )}
    </div>
  );
}

function RecommendationPanel({
  report,
  loading,
  onGenerate,
  onReview,
}: {
  report: RecommendationReport | null;
  loading: boolean;
  onGenerate: () => void;
  onReview: (
    content: RecommendationReportContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
}) {
  return (
    <section className="recommendation-panel">
      <div className="section-action-heading">
        <div>
          <span className="section-kicker">决策转化</span>
          <h3>人因结论与行动建议</h3>
          <p>将证据和统计结果转化为可回退、可监测、可审核的改进措施。</p>
        </div>
        {(!report || report.status === "stale" || report.status === "needs_revision") && (
          <button disabled={loading} onClick={onGenerate}>
            {report ? "重新生成人因建议" : "生成人因建议"}
          </button>
        )}
      </div>
      {!report && (
        <div className="dataset-empty">
          <strong>统计结果已批准</strong>
          <p>可以生成带证据引用、风险优先级、实施步骤和验证指标的建议草案。</p>
        </div>
      )}
      {report && (
        <RecommendationReportEditor
          key={report.id}
          report={report}
          loading={loading}
          onReview={onReview}
        />
      )}
    </section>
  );
}

function RecommendationReportEditor({
  report,
  loading,
  onReview,
}: {
  report: RecommendationReport;
  loading: boolean;
  onReview: (
    content: RecommendationReportContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
}) {
  const [content, setContent] = useState<RecommendationReportContent>({
    executive_summary: report.executive_summary,
    conclusions: report.conclusions,
    recommendations: report.recommendations,
    implementation_sequence: report.implementation_sequence,
    monitoring_plan: report.monitoring_plan,
    report_limitations: report.report_limitations,
  });
  const [note, setNote] = useState(report.reviewer_note ?? "");
  const orderedRecommendations = content.implementation_sequence
    .map((id) => content.recommendations.find((item) => item.id === id))
    .filter((item): item is HumanFactorsRecommendation => Boolean(item));
  return (
    <div className="recommendation-report">
      <div className="dataset-version-heading">
        <div>
          <h4>人因建议报告</h4>
          <small>{report.generation.generator} · {report.generation.prompt_version}</small>
        </div>
        <span className={`recommendation-status ${report.status}`}>{recommendationStatusLabel(report.status)}</span>
      </div>
      {report.status === "stale" && <div className="approval-readiness">上游证据、实验或统计结果已经变化，请重新生成建议。</div>}
      <label>
        执行摘要
        <textarea rows={5} value={content.executive_summary} onChange={(event) => setContent((current) => ({ ...current, executive_summary: event.target.value }))} />
      </label>

      <div className="recommendation-section">
        <h4>人因结论</h4>
        {content.conclusions.map((conclusion, index) => (
          <div className="conclusion-card" key={conclusion.id}>
            <div className="field-grid">
              <label>
                结论方向
                <select value={conclusion.direction} onChange={(event) => setContent((current) => ({ ...current, conclusions: current.conclusions.map((item, itemIndex) => itemIndex === index ? { ...item, direction: event.target.value as HumanFactorsConclusion["direction"] } : item) }))}>
                  <option value="supported">得到支持</option>
                  <option value="not_supported">未得到支持</option>
                  <option value="inconclusive">证据不足</option>
                </select>
              </label>
              <label>
                结论置信度
                <ConfidenceSelect value={conclusion.confidence} onChange={(value) => setContent((current) => ({ ...current, conclusions: current.conclusions.map((item, itemIndex) => itemIndex === index ? { ...item, confidence: value } : item) }))} />
              </label>
            </div>
            <label>
              结论陈述
              <textarea rows={3} value={conclusion.statement} onChange={(event) => setContent((current) => ({ ...current, conclusions: current.conclusions.map((item, itemIndex) => itemIndex === index ? { ...item, statement: event.target.value } : item) }))} />
            </label>
            <div className="statistical-basis">
              <strong>锁定的统计依据</strong>
              <span>{conclusion.statistical_basis}</span>
            </div>
            <label>
              实际意义
              <textarea rows={3} value={conclusion.practical_significance} onChange={(event) => setContent((current) => ({ ...current, conclusions: current.conclusions.map((item, itemIndex) => itemIndex === index ? { ...item, practical_significance: event.target.value } : item) }))} />
            </label>
            <label>
              适用范围
              <textarea rows={3} value={conclusion.applicability} onChange={(event) => setContent((current) => ({ ...current, conclusions: current.conclusions.map((item, itemIndex) => itemIndex === index ? { ...item, applicability: event.target.value } : item) }))} />
            </label>
            <StringListField label="结论限制" value={conclusion.limitations} onChange={(value) => setContent((current) => ({ ...current, conclusions: current.conclusions.map((item, itemIndex) => itemIndex === index ? { ...item, limitations: value } : item) }))} />
            <small className="trace-ids">证据引用：{conclusion.evidence_item_ids.join(", ")} · 分析结果：{conclusion.analysis_result_id}</small>
          </div>
        ))}
      </div>

      <div className="recommendation-section">
        <h4>行动建议</h4>
        {content.recommendations.map((recommendation, index) => (
          <div className={`recommendation-card priority-${recommendation.priority}`} key={recommendation.id}>
            <div className="recommendation-card-heading">
              <span>建议 {index + 1}</span>
              <div>
                <select value={recommendation.priority} onChange={(event) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, priority: event.target.value as HumanFactorsRecommendation["priority"] } : item) }))}>
                  <option value="critical">关键</option><option value="high">高</option><option value="medium">中</option><option value="low">低</option>
                </select>
                <ConfidenceSelect value={recommendation.confidence} onChange={(value) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, confidence: value } : item) }))} />
              </div>
            </div>
            <div className="field-grid">
              <label>
                标题
                <input value={recommendation.title} onChange={(event) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, title: event.target.value } : item) }))} />
              </label>
              <label>
                类型
                <select value={recommendation.category} onChange={(event) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, category: event.target.value as HumanFactorsRecommendation["category"] } : item) }))}>
                  <option value="work_system_design">工作系统设计</option><option value="interface_design">界面设计</option><option value="procedure">程序与流程</option><option value="training">培训</option><option value="environment">环境</option><option value="monitoring">监测</option><option value="further_research">进一步研究</option>
                </select>
              </label>
            </div>
            <label>行动内容<textarea rows={4} value={recommendation.action} onChange={(event) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, action: event.target.value } : item) }))} /></label>
            <label>所应对风险<textarea rows={2} value={recommendation.risk_addressed} onChange={(event) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, risk_addressed: event.target.value } : item) }))} /></label>
            <label>建议依据<textarea rows={3} value={recommendation.rationale} onChange={(event) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, rationale: event.target.value } : item) }))} /></label>
            <label>预期收益<textarea rows={2} value={recommendation.expected_benefit} onChange={(event) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, expected_benefit: event.target.value } : item) }))} /></label>
            <div className="field-grid">
              <StringListField label="实施步骤" value={recommendation.implementation_steps} onChange={(value) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, implementation_steps: value } : item) }))} />
              <StringListField label="验证指标" value={recommendation.verification_metrics} onChange={(value) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, verification_metrics: value } : item) }))} />
            </div>
            <StringListField label="实施约束" value={recommendation.constraints} onChange={(value) => setContent((current) => ({ ...current, recommendations: current.recommendations.map((item, itemIndex) => itemIndex === index ? { ...item, constraints: value } : item) }))} />
            <small className="trace-ids">证据引用：{recommendation.evidence_item_ids.join(", ")} · 分析结果：{recommendation.analysis_result_id}</small>
          </div>
        ))}
      </div>

      <div className="recommendation-section implementation-order">
        <h4>建议实施顺序</h4>
        {orderedRecommendations.map((recommendation, index) => <div key={recommendation.id}><span>{index + 1}</span><strong>{recommendation.title}</strong><small>{recommendationPriorityLabel(recommendation.priority)}优先级</small></div>)}
      </div>
      <div className="field-grid">
        <StringListField label="持续监测计划" value={content.monitoring_plan} onChange={(value) => setContent((current) => ({ ...current, monitoring_plan: value }))} />
        <StringListField label="报告整体限制" value={content.report_limitations} onChange={(value) => setContent((current) => ({ ...current, report_limitations: value }))} />
      </div>
      <label>
        报告复核备注
        <textarea rows={3} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="analysis-actions">
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3 || report.status === "stale"} onClick={() => onReview(content, "needs_revision", note)}>标记需修订</button>
        <button className="approve-analysis" disabled={loading || report.status === "stale"} onClick={() => onReview(content, "approved", note)}>批准人因建议</button>
      </div>
    </div>
  );
}

