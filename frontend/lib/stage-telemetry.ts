import {
  STAGE_TITLES,
  type AnalysisWorkspace,
  type DatasetRegistry,
  type EvidenceReview,
  type ExperimentPlan,
  type Project,
  type RecommendationReport,
  type StudyPreparation,
} from "./types.ts";

export type StageTone = "sage" | "ochre" | "rust" | "cobalt" | "muted";

export interface StageStepDescriptor {
  readonly index: number;
  readonly code: string;
  readonly title: string;
  readonly badge: string;
  readonly tone: StageTone;
  readonly reachable: boolean;
  readonly active: boolean;
  readonly stale: boolean;
  readonly completed: boolean;
}

export interface WorkspaceStateInput {
  readonly project: Project | null;
  readonly evidence: EvidenceReview | null;
  readonly experimentPlan: ExperimentPlan | null;
  readonly preparation: StudyPreparation | null;
  readonly datasetRegistry: DatasetRegistry | null;
  readonly analysisWorkspace: AnalysisWorkspace | null;
  readonly recommendationReport: RecommendationReport | null;
}

export function computeCurrentStep(workspace: WorkspaceStateInput): number {
  if (
    workspace.recommendationReport ||
    workspace.analysisWorkspace?.result?.status === "approved"
  ) {
    return 4;
  }
  if (
    workspace.datasetRegistry ||
    workspace.preparation?.data_contract?.status === "approved"
  ) {
    return 3;
  }
  if (workspace.experimentPlan) {
    return 2;
  }
  if (workspace.evidence || workspace.project?.stage === "problem_frame_approved") {
    return 1;
  }
  return 0;
}

export function computeStageSteps(
  workspace: WorkspaceStateInput,
  activeStep: number,
): StageStepDescriptor[] {
  const currentStep = computeCurrentStep(workspace);
  const {
    project,
    evidence,
    experimentPlan,
    preparation,
    analysisWorkspace,
    recommendationReport,
  } = workspace;

  const statuses: Array<{ badge: string; tone: StageTone; stale: boolean; completed: boolean }> = [
    (() => {
      if (project?.stage === "problem_frame_approved") {
        return { badge: "已批准", tone: "sage" as const, stale: false, completed: true };
      }
      if (project?.stage === "problem_frame_review") {
        return { badge: "待审批", tone: "ochre" as const, stale: false, completed: false };
      }
      if (project?.stage === "clarification_required") {
        return { badge: "澄清中", tone: "ochre" as const, stale: false, completed: false };
      }
      return { badge: "进行中", tone: "cobalt" as const, stale: false, completed: false };
    })(),
    (() => {
      if (evidence?.stale) {
        return { badge: "已过期", tone: "rust" as const, stale: true, completed: false };
      }
      if (evidence?.synthesis?.status === "approved") {
        return { badge: "已批准", tone: "sage" as const, stale: false, completed: true };
      }
      if (evidence) {
        return {
          badge: evidence.stage === "search_plan_review" ? "待审批" : "检索中",
          tone: "ochre" as const,
          stale: false,
          completed: false,
        };
      }
      if (currentStep >= 1) {
        return { badge: "待启动", tone: "ochre" as const, stale: false, completed: false };
      }
      return { badge: "待上游", tone: "muted" as const, stale: false, completed: false };
    })(),
    (() => {
      const stale =
        experimentPlan?.status === "stale" ||
        preparation?.power_analysis?.status === "stale" ||
        preparation?.data_contract?.status === "stale";
      if (stale) {
        return { badge: "已过期", tone: "rust" as const, stale: true, completed: false };
      }
      if (preparation?.data_contract?.status === "approved") {
        return { badge: "已批准", tone: "sage" as const, stale: false, completed: true };
      }
      if (experimentPlan || currentStep >= 2) {
        return { badge: "待审批", tone: "ochre" as const, stale: false, completed: false };
      }
      return { badge: "待上游", tone: "muted" as const, stale: false, completed: false };
    })(),
    (() => {
      const stale =
        analysisWorkspace?.plan?.status === "stale" ||
        analysisWorkspace?.result?.status === "stale";
      if (stale) {
        return { badge: "已过期", tone: "rust" as const, stale: true, completed: false };
      }
      if (analysisWorkspace?.result?.status === "approved") {
        return { badge: "已批准", tone: "sage" as const, stale: false, completed: true };
      }
      if (currentStep >= 3) {
        return { badge: "待审批", tone: "ochre" as const, stale: false, completed: false };
      }
      return { badge: "待上游", tone: "muted" as const, stale: false, completed: false };
    })(),
    (() => {
      if (recommendationReport?.status === "stale") {
        return { badge: "已过期", tone: "rust" as const, stale: true, completed: false };
      }
      if (recommendationReport?.status === "approved") {
        return { badge: "已批准", tone: "sage" as const, stale: false, completed: true };
      }
      if (currentStep >= 4) {
        return { badge: "待审批", tone: "ochre" as const, stale: false, completed: false };
      }
      return { badge: "待上游", tone: "muted" as const, stale: false, completed: false };
    })(),
  ];

  return STAGE_TITLES.map((title, index) => ({
    index,
    code: String(index + 1).padStart(2, "0"),
    title,
    badge: statuses[index].badge,
    tone: statuses[index].tone,
    reachable: index <= currentStep,
    active: index === activeStep,
    stale: statuses[index].stale,
    completed: statuses[index].completed,
  }));
}
