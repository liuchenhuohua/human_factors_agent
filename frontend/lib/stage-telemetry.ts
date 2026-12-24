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

export interface AuditTelemetry {
  readonly artifactCode: string;
  readonly rev: string;
  readonly hashLabel: string;
  readonly updatedAt: string;
  readonly gateLabel: string;
  readonly gateTone: StageTone;
}

function formatShortHash(raw: string | null | undefined): string {
  if (!raw) return "—";
  const cleaned = raw.replace(/^W\//, "").replace(/^"|"$/g, "").trim();
  if (!cleaned) return "—";
  return cleaned.length > 12 ? `${cleaned.slice(0, 8)}…${cleaned.slice(-4)}` : cleaned;
}

function formatIsoTimestamp(raw: string | null | undefined): string {
  if (!raw) return "—";
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  })
    .format(parsed)
    .replaceAll("/", "-");
}

function shortProjectPrefix(projectId: string | null | undefined): string {
  if (!projectId) return "—";
  return projectId.slice(0, 8).toUpperCase();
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

export function computeAuditTelemetry(
  activeStep: number,
  workspace: WorkspaceStateInput,
  etag: string | null,
): AuditTelemetry {
  const {
    project,
    evidence,
    experimentPlan,
    preparation,
    datasetRegistry,
    analysisWorkspace,
    recommendationReport,
  } = workspace;
  const prefix = shortProjectPrefix(project?.id);

  if (activeStep === 0) {
    const gate =
      project?.stage === "problem_frame_approved"
        ? { label: "APPROVED", tone: "sage" as const }
        : project?.stage === "problem_frame_review"
          ? { label: "PENDING", tone: "ochre" as const }
          : project?.stage === "clarification_required"
            ? { label: "CLARIFY", tone: "ochre" as const }
            : { label: "INTAKE", tone: "cobalt" as const };
    return {
      artifactCode: `PF-${prefix}`,
      rev: project?.problem_frame ? `v${project.problem_frame_version}` : "v0",
      hashLabel: formatShortHash(etag),
      updatedAt: formatIsoTimestamp(project?.problem_frame?.generation.generated_at),
      gateLabel: gate.label,
      gateTone: gate.tone,
    };
  }

  if (activeStep === 1) {
    const gate = evidence?.stale
      ? { label: "STALE", tone: "rust" as const }
      : evidence?.synthesis?.status === "approved"
        ? { label: "APPROVED", tone: "sage" as const }
        : { label: "PENDING", tone: "ochre" as const };
    const latestDocHash = evidence?.documents.at(-1)?.sha256;
    return {
      artifactCode: `EV-${prefix}`,
      rev: evidence?.synthesis ? "synthesis" : evidence?.stage === "screening" ? "screening" : "plan",
      hashLabel: formatShortHash(latestDocHash ?? etag),
      updatedAt: formatIsoTimestamp(
        evidence?.synthesis?.generation.generated_at ??
          evidence?.search_plan.generation.generated_at,
      ),
      gateLabel: gate.label,
      gateTone: gate.tone,
    };
  }

  if (activeStep === 2) {
    const stale =
      experimentPlan?.status === "stale" ||
      preparation?.power_analysis?.status === "stale" ||
      preparation?.data_contract?.status === "stale";
    const gate = stale
      ? { label: "STALE", tone: "rust" as const }
      : preparation?.data_contract?.status === "approved"
        ? { label: "APPROVED", tone: "sage" as const }
        : { label: "PENDING", tone: "ochre" as const };
    return {
      artifactCode: `EX-${prefix}`,
      rev: experimentPlan ? `id:${experimentPlan.id.slice(0, 6)}` : "v0",
      hashLabel: formatShortHash(etag),
      updatedAt: formatIsoTimestamp(experimentPlan?.generation.generated_at),
      gateLabel: gate.label,
      gateTone: gate.tone,
    };
  }

  if (activeStep === 3) {
    const activeDataset = datasetRegistry?.datasets.find(
      (item) => item.id === datasetRegistry.active_dataset_id,
    );
    const stale =
      analysisWorkspace?.plan?.status === "stale" ||
      analysisWorkspace?.result?.status === "stale";
    const gate = stale
      ? { label: "STALE", tone: "rust" as const }
      : analysisWorkspace?.result?.status === "approved"
        ? { label: "APPROVED", tone: "sage" as const }
        : { label: "PENDING", tone: "ochre" as const };
    return {
      artifactCode: `AN-${prefix}`,
      rev: activeDataset ? `data-v${activeDataset.version}` : "plan",
      hashLabel: formatShortHash(activeDataset?.sha256 ?? etag),
      updatedAt: formatIsoTimestamp(activeDataset?.created_at),
      gateLabel: gate.label,
      gateTone: gate.tone,
    };
  }

  const gate =
    recommendationReport?.status === "stale"
      ? { label: "STALE", tone: "rust" as const }
      : recommendationReport?.status === "approved"
        ? { label: "APPROVED", tone: "sage" as const }
        : { label: "PENDING", tone: "ochre" as const };
  return {
    artifactCode: `REC-${prefix}`,
    rev: recommendationReport ? `id:${recommendationReport.id.slice(0, 6)}` : "v0",
    hashLabel: formatShortHash(etag),
    updatedAt: formatIsoTimestamp(recommendationReport?.generation.generated_at),
    gateLabel: gate.label,
    gateTone: gate.tone,
  };
}
