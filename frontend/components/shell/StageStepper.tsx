"use client";

import type { StageStepDescriptor } from "../../lib/stage-telemetry";

export interface StageStepperProps {
  readonly steps: StageStepDescriptor[];
  readonly onSelect: (index: number) => void;
}

export function StageStepper({ steps, onSelect }: StageStepperProps) {
  return (
    <nav className="workflow-strip" aria-label="研究工作流阶段">
      {steps.map((step) => {
        const stateClass = step.active
          ? step.stale
            ? "active stale"
            : "active"
          : step.stale
            ? "stale"
            : step.completed
              ? "done"
              : step.reachable
                ? "current"
                : "locked";
        return (
          <button
            type="button"
            className={`workflow-step ${stateClass}`}
            disabled={!step.reachable}
            key={step.code}
            onClick={() => onSelect(step.index)}
            aria-current={step.active ? "step" : undefined}
            title={
              step.reachable
                ? `切换至 ${step.code} ${step.title}（${step.badge}）`
                : `需先完成并批准上游阶段后解锁`
            }
          >
            <div className="step-top">
              <span className="step-code mono-num">
                {!step.reachable ? (
                  <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <rect x="4" y="11" width="16" height="10" rx="2" />
                    <path d="M8 11V7a4 4 0 0 1 8 0v4" />
                  </svg>
                ) : step.completed && !step.active ? (
                  <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M20 6L9 17l-5-5" />
                  </svg>
                ) : null}
                {step.code}
              </span>
              <span className={`step-badge tone-${step.tone}`}>{step.badge}</span>
            </div>
            <span className="step-title">{step.title}</span>
          </button>
        );
      })}
    </nav>
  );
}
