"use client";

import type { AuditTelemetry } from "../../lib/stage-telemetry";

export interface AuditMetadataStripProps {
  readonly telemetry: AuditTelemetry;
}

export function AuditMetadataStrip({ telemetry }: AuditMetadataStripProps) {
  return (
    <div className="audit-strip mono-num" aria-label="产物审计元数据">
      <span className="audit-item">
        <span className="audit-key">ARTIFACT</span>
        <strong>{telemetry.artifactCode}</strong>
      </span>
      <span className="audit-sep" aria-hidden="true">|</span>
      <span className="audit-item">
        <span className="audit-key">REV</span>
        <strong>{telemetry.rev}</strong>
      </span>
      <span className="audit-sep" aria-hidden="true">|</span>
      <span className="audit-item">
        <span className="audit-key">HASH</span>
        <strong>{telemetry.hashLabel}</strong>
      </span>
      <span className="audit-sep" aria-hidden="true">|</span>
      <span className="audit-item">
        <span className="audit-key">UPDATED</span>
        <strong>{telemetry.updatedAt}</strong>
      </span>
      <span className="audit-sep" aria-hidden="true">|</span>
      <span className="audit-item">
        <span className="audit-key">GATE</span>
        <strong className={`audit-gate tone-text-${telemetry.gateTone}`}>
          {telemetry.gateLabel}
        </strong>
      </span>
    </div>
  );
}
