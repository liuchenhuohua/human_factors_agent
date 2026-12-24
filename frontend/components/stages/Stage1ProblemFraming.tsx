"use client";

import { useState, type FormEvent } from "react";
import type {
  ClarificationQuestion,
  ProblemFrame,
  ProblemFrameContent,
  Project,
} from "../../lib/types";
import { ArtifactList } from "../shared/FormFields";
import { ApprovalGateBar } from "../shell/ApprovalGateBar";

export interface Stage1ProblemFramingProps {
  readonly project: Project;
  readonly answers: Record<string, string>;
  readonly editing: boolean;
  readonly revisionFeedback: string;
  readonly loading: boolean;
  readonly onAnswer: (id: string, value: string) => void;
  readonly onSubmitClarifications: (event: FormEvent<HTMLFormElement>) => void;
  readonly onStartEdit: () => void;
  readonly onCancelEdit: () => void;
  readonly onSaveEdit: (content: ProblemFrameContent) => void;
  readonly onApprove: () => void;
  readonly onRevisionFeedbackChange: (value: string) => void;
  readonly onRequestRevision: () => void;
  readonly onReopen: () => void;
  readonly onGoNext?: () => void;
}

export function Stage1ProblemFraming({
  project,
  answers,
  editing,
  revisionFeedback,
  loading,
  onAnswer,
  onSubmitClarifications,
  onStartEdit,
  onCancelEdit,
  onSaveEdit,
  onApprove,
  onRevisionFeedbackChange,
  onRequestRevision,
  onReopen,
  onGoNext,
}: Stage1ProblemFramingProps) {
  return (
    <div className="stage-content">
      {project.stage === "problem_frame_review" && !editing && (
        <ApprovalGateBar
          tone="ochre"
          title="Stage 01 · 问题界定门控待审批"
          subtitle="请审阅研究问题、人因构念、候选指标与假设；可直接编辑、提出修订意见，或批准并进入文献证据阶段。"
          actions={
            <>
              <button
                type="button"
                className="secondary-button inline-btn"
                disabled={loading}
                onClick={onStartEdit}
              >
                直接编辑
              </button>
              <button
                type="button"
                className="primary-button compact"
                disabled={loading}
                onClick={onApprove}
              >
                批准当前版本
              </button>
            </>
          }
        />
      )}

      {project.stage === "problem_frame_approved" && !editing && (
        <ApprovalGateBar
          tone="sage"
          title={`Stage 01 · 问题界定门控已批准（第 ${project.problem_frame_version} 版）`}
          subtitle="已锁定研究边界与核心指标；如需修订问题框架，可显式重开并自动将下游产物标记为已过期。"
          actions={
            <>
              <button
                type="button"
                className="secondary-button inline-btn"
                disabled={loading}
                onClick={onReopen}
              >
                重开界定
              </button>
              {onGoNext && (
                <button
                  type="button"
                  className="primary-button compact"
                  disabled={loading}
                  onClick={onGoNext}
                >
                  进入 02 文献证据 →
                </button>
              )}
            </>
          }
        />
      )}

      {project.stage === "clarification_required" && (
        <ClarificationForm
          questions={project.clarification_questions}
          answers={answers}
          loading={loading}
          onAnswer={onAnswer}
          onSubmit={onSubmitClarifications}
        />
      )}

      {project.problem_frame && !editing && (
        <ProblemFrameView
          project={project}
          frame={project.problem_frame}
          version={project.problem_frame_version}
        />
      )}

      {project.problem_frame && editing && (
        <ProblemFrameEditor
          frame={project.problem_frame}
          loading={loading}
          onCancel={onCancelEdit}
          onSave={onSaveEdit}
        />
      )}

      {project.stage === "problem_frame_review" && !editing && (
        <div className="revision-strip">
          <label htmlFor="pf-revision-feedback">按意见重新生成</label>
          <div className="revision-strip-row">
            <textarea
              id="pf-revision-feedback"
              value={revisionFeedback}
              onChange={(event) => onRevisionFeedbackChange(event.target.value)}
              rows={2}
              placeholder="说明需要调整的方向，例如：进一步考虑操作经验的混杂影响"
            />
            <button
              type="button"
              className="secondary-button inline-btn"
              disabled={loading || revisionFeedback.trim().length < 3}
              title={
                revisionFeedback.trim().length < 3
                  ? "请至少输入 3 个字符的修订意见"
                  : undefined
              }
              onClick={onRequestRevision}
            >
              根据意见重新生成
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function ClarificationForm({
  questions,
  answers,
  loading,
  onAnswer,
  onSubmit,
}: {
  readonly questions: ClarificationQuestion[];
  readonly answers: Record<string, string>;
  readonly loading: boolean;
  readonly onAnswer: (id: string, value: string) => void;
  readonly onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <form className="clarification-form" onSubmit={onSubmit}>
      <div className="form-intro">
        <strong>发现 {questions.length} 个关键信息缺口</strong>
        <p>这些回答会写入项目审计记录，并直接影响研究问题界定和指标操作化选择。</p>
      </div>
      {questions.map((question, index) => (
        <label className="question-card" key={question.id}>
          <span className="question-number mono-num">0{index + 1}</span>
          <span>{question.prompt}</span>
          <small>{question.rationale}</small>
          <textarea
            required
            rows={3}
            value={answers[question.id] ?? ""}
            onChange={(event) => onAnswer(question.id, event.target.value)}
            placeholder="输入目前掌握的信息；不确定时也可以明确说明。"
          />
        </label>
      ))}
      <div className="editor-actions">
        <button className="primary-button" disabled={loading} type="submit">
          {loading ? "正在生成问题界定…" : "提交回答并生成草案 →"}
        </button>
      </div>
    </form>
  );
}

function ProblemFrameView({
  project,
  frame,
  version,
}: {
  readonly project: Project;
  readonly frame: ProblemFrame;
  readonly version: number;
}) {
  return (
    <div className="artifact">
      <div className="kv-section">
        <div className="kv-row">
          <span className="kv-key">研究对象与情境</span>
          <div className="kv-val">
            {project.intake.population} · {project.intake.context}
          </div>
        </div>
        <div className="kv-row">
          <span className="kv-key">核心研究问题</span>
          <div className="kv-val research-question-text">{frame.research_question}</div>
        </div>
        <div className="kv-row">
          <span className="kv-key">生成来源与版本</span>
          <div className="kv-val artifact-meta-inline mono-num">
            <span className="hash-pill">v{version}</span>
            <span className="hash-pill">
              {frame.generation.generator === "human"
                ? "人工编辑"
                : frame.generation.model ?? "本地规则"}
            </span>
            <span className="hash-pill">prompt:{frame.generation.prompt_version}</span>
          </div>
        </div>
      </div>

      <ArtifactList title="候选人因构念" items={frame.human_factors_constructs} accent />
      <ArtifactList title="候选结果指标" items={frame.candidate_outcomes} />
      <ArtifactList title="当前假设" items={frame.assumptions} />
      <ArtifactList title="必须澄清的不确定性" items={frame.uncertainties} warning />
    </div>
  );
}

function ProblemFrameEditor({
  frame,
  loading,
  onCancel,
  onSave,
}: {
  readonly frame: ProblemFrame;
  readonly loading: boolean;
  readonly onCancel: () => void;
  readonly onSave: (content: ProblemFrameContent) => void;
}) {
  const [content, setContent] = useState<ProblemFrameContent>({
    research_question: frame.research_question,
    human_factors_constructs: frame.human_factors_constructs,
    candidate_outcomes: frame.candidate_outcomes,
    assumptions: frame.assumptions,
    uncertainties: frame.uncertainties,
  });

  function updateList(
    field: keyof Omit<ProblemFrameContent, "research_question">,
    value: string,
  ) {
    setContent((current) => ({
      ...current,
      [field]: value
        .split("\n")
        .map((item) => item.trim())
        .filter(Boolean),
    }));
  }

  return (
    <div className="editor-form">
      <label>
        研究问题
        <textarea
          rows={4}
          value={content.research_question}
          onChange={(event) =>
            setContent((current) => ({
              ...current,
              research_question: event.target.value,
            }))
          }
        />
      </label>
      {(
        [
          ["human_factors_constructs", "候选人因构念"],
          ["candidate_outcomes", "候选结果指标"],
          ["assumptions", "当前假设"],
          ["uncertainties", "不确定性"],
        ] as const
      ).map(([field, label]) => (
        <label key={field}>
          {label} <small>每行一项</small>
          <textarea
            rows={4}
            value={content[field].join("\n")}
            onChange={(event) => updateList(field, event.target.value)}
          />
        </label>
      ))}
      <div className="editor-actions">
        <button type="button" className="secondary-button inline-btn" onClick={onCancel}>
          取消
        </button>
        <button
          type="button"
          className="primary-button compact"
          disabled={loading}
          onClick={() => onSave(content)}
        >
          保存为新版本
        </button>
      </div>
    </div>
  );
}
