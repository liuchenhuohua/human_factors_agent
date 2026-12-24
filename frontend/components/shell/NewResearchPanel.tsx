"use client";

import type { FormEvent } from "react";

export interface NewResearchPanelProps {
  readonly loading: boolean;
  readonly canReturn: boolean;
  readonly onReturn: () => void;
  readonly onSubmit: (event: FormEvent<HTMLFormElement>) => Promise<void>;
}

export function NewResearchPanel({
  loading,
  canReturn,
  onReturn,
  onSubmit,
}: NewResearchPanelProps) {
  return (
    <section className="intake-page" aria-labelledby="new-research-title">
      <header className="intake-page-header">
        <div>
          <h1 id="new-research-title">新建人因工程研究项目</h1>
          <p>定义研究场景、核心痛点与初步约束，提交后将自动进入「01 问题界定」并等待人工审批确认。</p>
        </div>
        {canReturn && (
          <button type="button" className="secondary-button inline-btn" onClick={onReturn}>
            ← 返回当前工作区
          </button>
        )}
      </header>

      <form className="panel intake-panel" onSubmit={onSubmit}>
        <div className="intake-row">
          <label htmlFor="intake-name">
            项目标题 <span className="required-mark">*</span>
          </label>
          <input
            id="intake-name"
            name="name"
            minLength={2}
            required
            placeholder="例如：夜班装配工位认知负荷研究"
          />
          <small className="field-helper">简明概括研究对象与核心工况（至少 2 个字符）。</small>
        </div>

        <div className="intake-row">
          <label htmlFor="intake-pain-point">
            研究背景与痛点场景 <span className="required-mark">*</span>
          </label>
          <textarea
            id="intake-pain-point"
            name="pain_point"
            minLength={10}
            required
            rows={4}
            placeholder="说明观察到的作业任务、轮换时长、环境条件及现有痛点，不必急于给出原因……"
          />
          <small className="field-helper">至少 10 个字符；将用于澄清关键信息缺口与生成问题框架。</small>
        </div>

        <div className="intake-row intake-grid">
          <div className="form-field">
            <label htmlFor="intake-population">
              目标研究对象 <span className="required-mark">*</span>
            </label>
            <input
              id="intake-population"
              name="population"
              required
              placeholder="例如：具备 6 个月以上经验的夜班操作员"
            />
          </div>
          <div className="form-field">
            <label htmlFor="intake-context">
              使用或工位情境 <span className="required-mark">*</span>
            </label>
            <input
              id="intake-context"
              name="context"
              required
              placeholder="例如：连续 4 小时双任务装配工位"
            />
          </div>
        </div>

        <div className="intake-row">
          <label htmlFor="intake-constraints">
            已知约束与初步指标
          </label>
          <textarea
            id="intake-constraints"
            name="constraints"
            rows={3}
            placeholder={"测试时长不超过 30 分钟\n无法中断现有生产线\n拟观测：NASA-TLX、漏检率 (%)、响应时 (ms)"}
          />
          <small className="field-helper">每行一项，可选；提交后写入项目约束清单。</small>
        </div>

        <div className="intake-footer">
          <span className="intake-note">
            提交后创建草稿项目并生成 Stage 01 问题框架，所有后续阶段均受人工门控审计。
          </span>
          <div className="intake-actions">
            <button className="secondary-button inline-btn" type="reset" disabled={loading}>
              重置表单
            </button>
            <button className="primary-button" disabled={loading} type="submit">
              {loading ? "工作流运行中…" : "启动 01 问题界定 →"}
            </button>
          </div>
        </div>
      </form>
    </section>
  );
}
