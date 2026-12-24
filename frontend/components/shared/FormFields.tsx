"use client";

import type { RecommendationConfidence } from "../../lib/types";

export interface ArtifactListProps {
  readonly title: string;
  readonly items: string[];
  readonly accent?: boolean;
  readonly warning?: boolean;
}

export function ArtifactList({
  title,
  items,
  accent = false,
  warning = false,
}: ArtifactListProps) {
  return (
    <div className="artifact-section">
      <h3>{title}</h3>
      <div className={accent ? "chips" : "artifact-list"}>
        {items.map((item) =>
          accent ? (
            <span className="chip" key={item}>
              {item}
            </span>
          ) : (
            <div className={warning ? "list-item warning" : "list-item"} key={item}>
              <span aria-hidden="true">{warning ? "!" : "·"}</span>
              <span>{item}</span>
            </div>
          ),
        )}
      </div>
    </div>
  );
}

export interface StringListFieldProps {
  readonly label: string;
  readonly value: string[];
  readonly onChange: (value: string[]) => void;
}

export function StringListField({
  label,
  value,
  onChange,
}: StringListFieldProps) {
  return (
    <label>
      {label} <small>每行一项</small>
      <textarea
        rows={4}
        value={value.join("\n")}
        onChange={(event) =>
          onChange(
            event.target.value
              .split("\n")
              .map((item) => item.trim())
              .filter(Boolean),
          )
        }
      />
    </label>
  );
}

export interface NumericNullableFieldProps {
  readonly label: string;
  readonly value: number | null;
  readonly onChange: (value: number | null) => void;
  readonly min?: number;
  readonly max?: number;
  readonly step?: number;
}

export function NumericNullableField({
  label,
  value,
  onChange,
  min,
  max,
  step,
}: NumericNullableFieldProps) {
  return (
    <label>
      {label}
      <input
        type="number"
        value={value ?? ""}
        min={min}
        max={max}
        step={step}
        onChange={(event) =>
          onChange(event.target.value ? Number(event.target.value) : null)
        }
      />
    </label>
  );
}

export interface NumberListFieldProps {
  readonly label: string;
  readonly value: number[];
  readonly onChange: (value: number[]) => void;
}

export function NumberListField({
  label,
  value,
  onChange,
}: NumberListFieldProps) {
  return (
    <label>
      {label} <small>逗号分隔</small>
      <input
        value={value.join(", ")}
        onChange={(event) =>
          onChange(
            event.target.value
              .split(",")
              .map((item) => Number(item.trim()))
              .filter((item) => Number.isFinite(item) && item > 0),
          )
        }
      />
    </label>
  );
}

export interface ConfidenceSelectProps {
  readonly value: RecommendationConfidence;
  readonly onChange: (value: RecommendationConfidence) => void;
}

export function ConfidenceSelect({ value, onChange }: ConfidenceSelectProps) {
  return (
    <select
      aria-label="置信度"
      value={value}
      onChange={(event) =>
        onChange(event.target.value as RecommendationConfidence)
      }
    >
      <option value="high">高</option>
      <option value="moderate">中等</option>
      <option value="low">低</option>
      <option value="unclear">不明确</option>
    </select>
  );
}
