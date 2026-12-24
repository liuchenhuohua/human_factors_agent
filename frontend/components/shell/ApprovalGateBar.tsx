"use client";

import type { ReactNode } from "react";

export interface ApprovalGateBarProps {
  readonly tone: "sage" | "ochre" | "rust";
  readonly title: string;
  readonly subtitle: string;
  readonly actions?: ReactNode;
}

export function ApprovalGateBar({
  tone,
  title,
  subtitle,
  actions,
}: ApprovalGateBarProps) {
  return (
    <div className={`approval-gate-bar gate-${tone}`}>
      <div className="approval-gate-info">
        <div className="approval-gate-title">
          <span className={`gate-icon tone-text-${tone}`} aria-hidden="true">
            {tone === "sage" ? (
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="9" />
                <path d="M9 12l2 2 4-4" />
              </svg>
            ) : tone === "rust" ? (
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z" />
                <path d="M12 9v4" />
                <path d="M12 17h.01" />
              </svg>
            ) : (
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 8v4l2.5 1.5" />
              </svg>
            )}
          </span>
          <strong>{title}</strong>
        </div>
        <p>{subtitle}</p>
      </div>
      {actions && <div className="approval-gate-actions">{actions}</div>}
    </div>
  );
}
