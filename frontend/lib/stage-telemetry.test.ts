import assert from "node:assert/strict";
import test from "node:test";

import {
  computeAuditTelemetry,
  computeCurrentStep,
  computeStageSteps,
  type WorkspaceStateInput,
} from "./stage-telemetry.ts";
import type { EvidenceReview, Project } from "./types.ts";

const baseMeta = {
  generator: "human",
  model: null,
  prompt_version: "v1",
  generated_at: "2026-12-22T06:10:00Z",
};

function makeProject(stage: Project["stage"]): Project {
  return {
    id: "9f4c2a1b-1111-2222-3333-444455556666",
    stage,
    intake: {
      name: "夜班装配工位认知负荷研究",
      pain_point: "夜班后期漏检率升高",
      population: "装配操作员",
      context: "夜班双任务工位",
      constraints: [],
    },
    clarification_questions: [],
    clarification_answers: {},
    problem_frame: {
      research_question: "比较文本与图文指引对认知负荷的影响",
      human_factors_constructs: ["认知负荷"],
      candidate_outcomes: ["NASA-TLX"],
      assumptions: [],
      uncertainties: [],
      generation: baseMeta,
    },
    problem_frame_version: 2,
    review_history: [],
  };
}

function emptyWorkspace(project: Project | null): WorkspaceStateInput {
  return {
    project,
    evidence: null,
    experimentPlan: null,
    preparation: null,
    datasetRegistry: null,
    analysisWorkspace: null,
    recommendationReport: null,
  };
}

test("computeCurrentStep unlocks stage 2 after problem frame approval", () => {
  assert.equal(computeCurrentStep(emptyWorkspace(makeProject("problem_frame_review"))), 0);
  assert.equal(computeCurrentStep(emptyWorkspace(makeProject("problem_frame_approved"))), 1);
});

test("computeStageSteps marks evidence stale and keeps downstream locked", () => {
  const staleEvidence: EvidenceReview = {
    id: "ev-1",
    project_id: "9f4c2a1b-1111-2222-3333-444455556666",
    stale: true,
    stage: "screening",
    search_plan: {
      query: "cognitive load",
      keywords: [],
      inclusion_criteria: [],
      exclusion_criteria: [],
      from_year: 2018,
      until_year: 2026,
      max_results: 20,
      generation: baseMeta,
    },
    candidates: [],
    documents: [],
    evidence_items: [],
    appraisals: [],
    synthesis: null,
  };

  const steps = computeStageSteps(
    { ...emptyWorkspace(makeProject("problem_frame_approved")), evidence: staleEvidence },
    1,
  );

  assert.equal(steps[0].badge, "已批准");
  assert.equal(steps[0].tone, "sage");
  assert.equal(steps[1].badge, "已过期");
  assert.equal(steps[1].tone, "rust");
  assert.equal(steps[1].stale, true);
  assert.equal(steps[1].active, true);
  assert.equal(steps[2].reachable, false);
  assert.equal(steps[2].badge, "待上游");
  assert.equal(steps[4].tone, "muted");
});

test("computeAuditTelemetry formats real project ETag and version without fabrication", () => {
  const telemetry = computeAuditTelemetry(
    0,
    emptyWorkspace(makeProject("problem_frame_approved")),
    '"9f4c2a1b3e0d7711"',
  );

  assert.equal(telemetry.artifactCode, "PF-9F4C2A1B");
  assert.equal(telemetry.rev, "v2");
  assert.equal(telemetry.hashLabel, "9f4c2a1b…7711");
  assert.equal(telemetry.gateLabel, "APPROVED");
  assert.equal(telemetry.gateTone, "sage");
});

test("computeAuditTelemetry returns dash when no hash or timestamp exists", () => {
  const telemetry = computeAuditTelemetry(
    0,
    emptyWorkspace({ ...makeProject("intake"), problem_frame: null }),
    null,
  );

  assert.equal(telemetry.hashLabel, "—");
  assert.equal(telemetry.updatedAt, "—");
  assert.equal(telemetry.rev, "v0");
  assert.equal(telemetry.gateLabel, "INTAKE");
});
