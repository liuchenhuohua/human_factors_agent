"use client";

import { FormEvent, useEffect, useRef, useState, type ReactNode } from "react";
import {
  checkApiHealth,
  describeApiError,
  type ApiHealthStatus,
} from "./api-status";
import { TaskCenter } from "./task-center";

type ProjectStage =
  | "intake"
  | "clarification_required"
  | "problem_frame_review"
  | "problem_frame_approved";

type ClarificationQuestion = {
  id: string;
  prompt: string;
  rationale: string;
};

type GenerationMetadata = {
  generator: string;
  model: string | null;
  prompt_version: string;
  generated_at: string;
};

type ProblemFrameContent = {
  research_question: string;
  human_factors_constructs: string[];
  candidate_outcomes: string[];
  assumptions: string[];
  uncertainties: string[];
};

type ProblemFrame = ProblemFrameContent & {
  generation: GenerationMetadata;
};

type Project = {
  id: string;
  stage: ProjectStage;
  intake: {
    name: string;
    pain_point: string;
    population: string;
    context: string;
    constraints: string[];
  };
  clarification_questions: ClarificationQuestion[];
  clarification_answers: Record<string, string>;
  problem_frame: ProblemFrame | null;
  problem_frame_version: number;
  review_history: Array<{
    action: "edited" | "revision_requested" | "approved";
    problem_frame_version: number;
    note: string | null;
  }>;
};

type SearchPlanContent = {
  query: string;
  keywords: string[];
  inclusion_criteria: string[];
  exclusion_criteria: string[];
  from_year: number | null;
  until_year: number | null;
  max_results: number;
};

type SearchPlan = SearchPlanContent & {
  generation: GenerationMetadata;
};

type LiteratureCandidate = {
  id: string;
  source: string;
  source_id: string;
  doi: string | null;
  title: string;
  authors: string[];
  publication_year: number | null;
  venue: string | null;
  url: string;
  work_type: string | null;
  screening_status: "unscreened" | "included" | "excluded";
  screening_reason: string | null;
};

type EvidenceDocument = {
  id: string;
  candidate_id: string;
  filename: string;
  byte_size: number;
  sha256: string;
  page_count: number;
};

type SourceExcerpt = {
  page_number: number;
  text: string;
  relevance: string;
};

type EvidenceItemContent = {
  research_questions: string[];
  study_design: string | null;
  participants: string | null;
  sample_size: number | null;
  task_context: string | null;
  independent_variables: string[];
  dependent_variables: string[];
  control_variables: string[];
  measures: string[];
  statistical_methods: string[];
  key_findings: string[];
  effect_sizes: string[];
  limitations: string[];
  source_excerpts: SourceExcerpt[];
};

type EvidenceItem = EvidenceItemContent & {
  id: string;
  candidate_id: string;
  document_id: string;
  status: "pending_review" | "approved" | "needs_revision";
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

type ReviewStatus = "pending_review" | "approved" | "needs_revision";
type AppraisalConcern = "low" | "some_concerns" | "high" | "unclear";
type AppraisalConfidence = "high" | "moderate" | "low" | "unclear";

type AppraisalJudgment = {
  concern: AppraisalConcern;
  rationale: string;
};

type EvidenceAppraisalContent = {
  design_appropriateness: AppraisalJudgment;
  sample_adequacy: AppraisalJudgment;
  measurement_validity: AppraisalJudgment;
  analysis_adequacy: AppraisalJudgment;
  bias_risk: AppraisalJudgment;
  directness: AppraisalJudgment;
  overall_confidence: AppraisalConfidence;
  strengths: string[];
  concerns: string[];
};

type EvidenceAppraisal = EvidenceAppraisalContent & {
  id: string;
  evidence_item_id: string;
  status: ReviewStatus;
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

type EvidenceMatrixRow = {
  evidence_item_id: string;
  candidate_id: string;
  citation: string;
  population_and_context: string;
  design_and_sample: string;
  exposures_or_interventions: string[];
  outcomes_and_measures: string[];
  findings_and_effects: string[];
  limitations: string[];
  appraisal_confidence: AppraisalConfidence;
};

type SynthesisClaim = {
  statement: string;
  evidence_item_ids: string[];
  confidence: AppraisalConfidence;
  rationale: string;
};

type EvidenceSynthesisContent = {
  matrix: EvidenceMatrixRow[];
  consistent_findings: SynthesisClaim[];
  conflicting_findings: SynthesisClaim[];
  evidence_gaps: string[];
  transferability_notes: string[];
  cautions: string[];
};

type EvidenceSynthesis = EvidenceSynthesisContent & {
  id: string;
  status: ReviewStatus;
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

type EvidenceReview = {
  id: string;
  project_id: string;
  stale?: boolean;
  stage: "search_plan_review" | "screening";
  search_plan: SearchPlan;
  candidates: LiteratureCandidate[];
  documents: EvidenceDocument[];
  evidence_items: EvidenceItem[];
  appraisals: EvidenceAppraisal[];
  synthesis: EvidenceSynthesis | null;
};

type ExperimentStatus = "pending_review" | "approved" | "needs_revision" | "stale";
type ExperimentDesignType =
  | "undecided"
  | "within_subjects"
  | "between_subjects"
  | "mixed"
  | "quasi_experimental";
type VariableRole =
  | "independent"
  | "dependent"
  | "control"
  | "covariate"
  | "manipulation_check";

type ExperimentPlanContent = {
  title: string;
  objective: string;
  design_type: ExperimentDesignType;
  hypotheses: Array<{
    statement: string;
    null_hypothesis: string;
    direction: "non_directional" | "increase" | "decrease";
    primary_outcome: string;
    evidence_item_ids: string[];
  }>;
  conditions: Array<{ name: string; description: string }>;
  variables: Array<{
    name: string;
    role: VariableRole;
    operational_definition: string;
    measurement_method: string;
    measurement_timing: string;
    evidence_item_ids: string[];
  }>;
  participant_plan: {
    target_population: string;
    inclusion_criteria: string[];
    exclusion_criteria: string[];
    recruitment_strategy: string;
    sampling_method: string;
  };
  sample_size_planning: {
    planned_primary_test: string;
    effect_size_metric: string | null;
    expected_effect_size: number | null;
    effect_size_basis: string;
    alpha: number | null;
    target_power: number | null;
    attrition_allowance: number | null;
    calculation_note: string;
  };
  randomization_plan: string;
  counterbalancing_plan: string;
  procedure: Array<{
    order: number;
    name: string;
    description: string;
    duration_minutes: number | null;
    data_collected: string[];
  }>;
  analysis_plan: Array<{
    hypothesis_index: number;
    method: string;
    outcome: string;
    predictors: string[];
    assumptions_to_check: string[];
    missing_data_strategy: string;
    multiplicity_strategy: string;
  }>;
  ethics_and_safety: string[];
  assumptions: string[];
  uncertainties: string[];
  evidence_grounded_decisions: Array<{
    decision: string;
    rationale: string;
    evidence_item_ids: string[];
  }>;
};

type ExperimentPlan = ExperimentPlanContent & {
  id: string;
  project_id: string;
  source_synthesis_id: string;
  status: ExperimentStatus;
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

type PreparationStatus = "pending_review" | "approved" | "needs_revision" | "stale";
type PowerTestType = "independent_t" | "paired_t" | "one_way_anova" | "correlation";

type PowerAnalysisRequest = {
  test_type: PowerTestType;
  effect_size: number;
  alpha: number;
  target_power: number;
  alternative: "two-sided" | "larger" | "smaller";
  groups: number;
  allocation_ratio: number;
  attrition_rate: number;
  sensitivity_effect_sizes: number[];
  sensitivity_powers: number[];
};

type PowerScenario = {
  effect_size: number;
  target_power: number;
  nominal_total_n: number;
  adjusted_total_n: number;
  nominal_per_group: number[];
  adjusted_per_group: number[];
};

type PowerAnalysis = {
  id: string;
  request: PowerAnalysisRequest;
  primary_result: PowerScenario;
  sensitivity_results: PowerScenario[];
  method: string;
  package_versions: Record<string, string>;
  status: PreparationStatus;
  reviewer_note: string | null;
};

type DataField = {
  key: string;
  label: string;
  role: string;
  data_type: "string" | "integer" | "float" | "category" | "boolean" | "datetime";
  unit: string | null;
  required: boolean;
  allowed_min: number | null;
  allowed_max: number | null;
  categories: string[];
  missing_values: string[];
  measurement_timing: string;
  source: string;
  sensitive: boolean;
  validation_rules: string[];
};

type DataContractContent = {
  row_grain: string;
  primary_key_fields: string[];
  fields: DataField[];
  collection_notes: string[];
};

type DataContract = DataContractContent & {
  id: string;
  status: PreparationStatus;
  reviewer_note: string | null;
};

type StudyPreparation = {
  project_id: string;
  power_analysis: PowerAnalysis | null;
  data_contract: DataContract | null;
};

type DatasetStatus =
  | "validation_failed"
  | "pending_review"
  | "analysis_ready"
  | "needs_revision"
  | "stale";

type QualityIssue = {
  code: string;
  severity: "error" | "warning";
  message: string;
  field_key: string | null;
  occurrence_count: number;
  row_numbers: number[];
};

type FieldQualitySummary = {
  field_key: string;
  missing_count: number;
  missing_rate: number;
  invalid_count: number;
  distinct_count: number;
};

type DataQualityReport = {
  row_count: number;
  column_count: number;
  error_count: number;
  warning_count: number;
  duplicate_primary_key_count: number;
  valid_for_analysis: boolean;
  issues: QualityIssue[];
  field_summaries: FieldQualitySummary[];
  validated_at: string;
  validator_version: string;
};

type DatasetVersion = {
  id: string;
  version: number;
  filename: string;
  byte_size: number;
  sha256: string;
  status: DatasetStatus;
  quality_report: DataQualityReport;
  reviewer_note: string | null;
  created_at: string;
};

type DatasetRegistry = {
  project_id: string;
  datasets: DatasetVersion[];
  active_dataset_id: string | null;
};

type AnalysisStatus = "pending_review" | "approved" | "needs_revision" | "stale";
type AnalysisTestType = "welch_t" | "paired_t" | "one_way_anova" | "pearson_correlation";

type AnalysisPlanContent = {
  test_type: AnalysisTestType;
  outcome_field: string;
  group_field: string | null;
  subject_field: string;
  predictor_field: string | null;
  group_values: string[];
  alpha: number;
  alternative: "two-sided" | "less" | "greater";
  aggregation: "subject_condition_mean" | "subject_mean";
  rationale: string;
  assumptions_to_check: string[];
  missing_data_strategy: "complete_case";
  multiplicity_strategy: string;
};

type StatisticalAnalysisPlan = AnalysisPlanContent & {
  id: string;
  status: AnalysisStatus;
  reviewer_note: string | null;
};

type AnalysisResult = {
  id: string;
  descriptives: Array<{
    group: string;
    n: number;
    mean: number;
    standard_deviation: number | null;
    median: number;
    minimum: number;
    maximum: number;
  }>;
  diagnostics: Array<{
    name: string;
    statistic: number | null;
    p_value: number | null;
    passed: boolean | null;
    interpretation: string;
  }>;
  test_result: {
    test_name: string;
    statistic_name: string;
    statistic: number;
    p_value: number;
    degrees_of_freedom: number[];
    estimate_name: string;
    estimate: number;
    confidence_level: number | null;
    confidence_interval: number[] | null;
    effect_size_name: string;
    effect_size: number;
    significant: boolean;
    conclusion: string;
  };
  rows_read: number;
  observations_analyzed: number;
  analysis_code_version: string;
  package_versions: Record<string, string>;
  status: AnalysisStatus;
  reviewer_note: string | null;
};

type AnalysisWorkspace = {
  project_id: string;
  plan: StatisticalAnalysisPlan | null;
  result: AnalysisResult | null;
};

type RecommendationStatus = "pending_review" | "approved" | "needs_revision" | "stale";
type RecommendationConfidence = "high" | "moderate" | "low" | "unclear";

type HumanFactorsConclusion = {
  id: string;
  statement: string;
  direction: "supported" | "not_supported" | "inconclusive";
  evidence_item_ids: string[];
  analysis_result_id: string;
  statistical_basis: string;
  practical_significance: string;
  confidence: RecommendationConfidence;
  applicability: string;
  limitations: string[];
};

type HumanFactorsRecommendation = {
  id: string;
  title: string;
  action: string;
  category: "work_system_design" | "interface_design" | "procedure" | "training" | "environment" | "monitoring" | "further_research";
  priority: "critical" | "high" | "medium" | "low";
  risk_addressed: string;
  rationale: string;
  evidence_item_ids: string[];
  analysis_result_id: string;
  expected_benefit: string;
  implementation_steps: string[];
  verification_metrics: string[];
  constraints: string[];
  confidence: RecommendationConfidence;
};

type RecommendationReportContent = {
  executive_summary: string;
  conclusions: HumanFactorsConclusion[];
  recommendations: HumanFactorsRecommendation[];
  implementation_sequence: string[];
  monitoring_plan: string[];
  report_limitations: string[];
};

type RecommendationReport = RecommendationReportContent & {
  id: string;
  status: RecommendationStatus;
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

type ProjectSummary = {
  id: string;
  name: string;
  stage: ProjectStage;
  current_step: string;
  completion_percent: number;
  final_report_status: RecommendationStatus | null;
  updated_at: string;
};

type ProjectWorkspaceSnapshot = {
  project: Project;
  evidence: EvidenceReview | null;
  experiment_plan: ExperimentPlan | null;
  preparation: StudyPreparation | null;
  datasets: DatasetRegistry | null;
  analysis: AnalysisWorkspace | null;
  recommendation_report: RecommendationReport | null;
  retrieved_at: string;
};

type UserAccount = {
  id: string;
  email: string;
  is_admin: boolean;
  created_at: string;
};

type AuthSession = {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
  user: UserAccount;
};

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export default function Home() {
  const [project, setProject] = useState<Project | null>(null);
  const [evidence, setEvidence] = useState<EvidenceReview | null>(null);
  const [experimentPlan, setExperimentPlan] = useState<ExperimentPlan | null>(null);
  const [preparation, setPreparation] = useState<StudyPreparation | null>(null);
  const [datasetRegistry, setDatasetRegistry] = useState<DatasetRegistry | null>(null);
  const [analysisWorkspace, setAnalysisWorkspace] = useState<AnalysisWorkspace | null>(null);
  const [recommendationReport, setRecommendationReport] = useState<RecommendationReport | null>(null);
  const [projectSummaries, setProjectSummaries] = useState<ProjectSummary[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [revisionFeedback, setRevisionFeedback] = useState("");
  const [editing, setEditing] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [currentUser, setCurrentUser] = useState<UserAccount | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [apiHealth, setApiHealth] = useState<ApiHealthStatus>("checking");
  const [revisionConflict, setRevisionConflict] = useState(false);
  const [viewStage, setViewStage] = useState<number | null>(null);
  const [showAdmin, setShowAdmin] = useState(false);
  const [exporting, setExporting] = useState(false);
  const workspaceRevision = useRef<string | null>(null);

  async function refreshApiHealth() {
    setApiHealth("checking");
    setApiHealth(await checkApiHealth(apiBase));
  }

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void refreshApiHealth();
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    let active = true;
    const storedToken = window.localStorage.getItem("hfa_access_token");
    if (!storedToken) {
      queueMicrotask(() => {
        if (active) setAuthReady(true);
      });
      return () => {
        active = false;
      };
    }
    fetch(`${apiBase}/api/auth/session`, {
      headers: { Authorization: `Bearer ${storedToken}` },
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("会话已失效");
        return (await response.json()) as UserAccount;
      })
      .then((user) => {
        if (!active) return;
        setAccessToken(storedToken);
        setCurrentUser(user);
      })
      .catch(() => {
        window.localStorage.removeItem("hfa_access_token");
      })
      .finally(() => {
        if (active) setAuthReady(true);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!accessToken || !currentUser) return;
    let active = true;
    fetch(`${apiBase}/api/workspaces`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("历史项目读取失败。");
        return (await response.json()) as ProjectSummary[];
      })
      .then((summaries) => {
        if (active) setProjectSummaries(summaries);
      })
      .catch((caught) => {
        if (active) {
          setError(caught instanceof Error ? caught.message : "历史项目读取失败。");
        }
      });
    return () => {
      active = false;
    };
  }, [accessToken, currentUser]);

  async function authorizedFetch(input: RequestInfo | URL, init: RequestInit = {}) {
    const headers = new Headers(init.headers);
    if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
    const method = (init.method ?? "GET").toUpperCase();
    const isProjectMutation =
      !["GET", "HEAD", "OPTIONS"].includes(method)
      && /\/api\/projects\/[0-9a-f-]+(?:\/|$)/i.test(String(input));
    if (isProjectMutation && workspaceRevision.current) {
      headers.set("If-Match", workspaceRevision.current);
    }
    const response = await fetch(input, { ...init, headers });
    const responseRevision = response.headers.get("ETag");
    if (response.status === 412 || response.status === 428) {
      setRevisionConflict(true);
    }
    if (response.ok && responseRevision) {
      workspaceRevision.current = responseRevision;
    }
    return response;
  }

  async function submitAuthentication(
    mode: "register" | "login",
    email: string,
    password: string,
  ) {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${apiBase}/api/auth/${mode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "登录失败，请检查输入。 ");
      }
      const session = (await response.json()) as AuthSession;
      setApiHealth("online");
      window.localStorage.setItem("hfa_access_token", session.access_token);
      setAccessToken(session.access_token);
      setCurrentUser(session.user);
      setProjectSummaries([]);
    } catch (caught) {
      if (caught instanceof TypeError) setApiHealth("offline");
      setError(describeApiError(caught, apiBase, "发生未知错误"));
    } finally {
      setLoading(false);
    }
  }

  async function logout() {
    if (accessToken) {
      await authorizedFetch(`${apiBase}/api/auth/logout`, { method: "POST" }).catch(
        () => null,
      );
    }
    window.localStorage.removeItem("hfa_access_token");
    setAccessToken(null);
    setCurrentUser(null);
    setProjectSummaries([]);
    setProject(null);
    setEvidence(null);
    setExperimentPlan(null);
    setPreparation(null);
    setDatasetRegistry(null);
    setAnalysisWorkspace(null);
    setRecommendationReport(null);
    workspaceRevision.current = null;
    setRevisionConflict(false);
    setError(null);
  }

  function resetWorkspaceState() {
    setProject(null);
    setEvidence(null);
    setExperimentPlan(null);
    setPreparation(null);
    setDatasetRegistry(null);
    setAnalysisWorkspace(null);
    setRecommendationReport(null);
    setAnswers({});
    setEditing(false);
    setViewStage(null);
    setRevisionConflict(false);
    workspaceRevision.current = null;
  }

  function startNewProject() {
    resetWorkspaceState();
    setError(null);
  }

  async function deleteProject(summary: ProjectSummary) {
    if (
      !window.confirm(
        `确定删除项目「${summary.name}」吗？\n项目的问题界定、证据、实验、数据和分析记录将被永久删除，且无法恢复。`,
      )
    ) {
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const headers = { Authorization: `Bearer ${accessToken}` };
      const snapshot = await fetch(`${apiBase}/api/projects/${summary.id}/workspace`, {
        headers,
      });
      if (!snapshot.ok) throw new Error("无法读取项目最新状态，删除已取消。");
      const etag = snapshot.headers.get("ETag");
      const response = await fetch(`${apiBase}/api/projects/${summary.id}`, {
        method: "DELETE",
        headers: etag ? { ...headers, "If-Match": etag } : headers,
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "项目删除失败。");
      }
      if (project?.id === summary.id) resetWorkspaceState();
      await refreshWorkspaces();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
    } finally {
      setLoading(false);
    }
  }

  async function refreshWorkspaces() {
    const response = await authorizedFetch(`${apiBase}/api/workspaces`);
    if (response.ok) {
      setProjectSummaries((await response.json()) as ProjectSummary[]);
    }
  }

  async function loadWorkspace(projectId: string) {
    setLoading(true);
    setError(null);
    workspaceRevision.current = null;
    try {
      const response = await authorizedFetch(`${apiBase}/api/projects/${projectId}/workspace`);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "项目恢复失败。");
      }
      const workspace = (await response.json()) as ProjectWorkspaceSnapshot;
      setProject(workspace.project);
      setEvidence(workspace.evidence);
      setExperimentPlan(workspace.experiment_plan);
      setPreparation(workspace.preparation);
      setDatasetRegistry(workspace.datasets);
      setAnalysisWorkspace(workspace.analysis);
      setRecommendationReport(workspace.recommendation_report);
      setAnswers(workspace.project.clarification_answers);
      setEditing(false);
      setViewStage(null);
      setRevisionConflict(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
    } finally {
      setLoading(false);
    }
  }

  async function refreshWorkspaceRevision(projectId: string) {
    const response = await authorizedFetch(
      `${apiBase}/api/projects/${projectId}/workspace`,
    );
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(body?.detail ?? "无法获取项目最新修订号。");
    }
  }

  async function downloadDecisionPackage(format: "docx" | "pdf" | "json") {
    if (!project) return;
    setExporting(true);
    setError(null);
    try {
      const response = await authorizedFetch(
        `${apiBase}/api/projects/${project.id}/decision-package.${format}`,
      );
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "决策包导出失败。");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `human-factors-${project.id}-decision-package.${format}`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
    } finally {
      setExporting(false);
    }
  }

  async function requestProject(path: string, init?: RequestInit) {
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(`${apiBase}${path}`, init);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "请求失败，请检查后端状态。");
      }
      const updated: Project = await response.json();
      setProject(updated);
      return updated;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const constraints = String(form.get("constraints") ?? "")
      .split("\n")
      .map((item) => item.trim())
      .filter(Boolean);
    resetWorkspaceState();
    const created = await requestProject("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: form.get("name"),
        pain_point: form.get("pain_point"),
        population: form.get("population"),
        context: form.get("context"),
        constraints,
      }),
    });
    if (created) {
      await refreshWorkspaceRevision(created.id);
      await refreshWorkspaces();
    }
  }

  async function submitClarifications(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!project) return;
    await requestProject(`/api/projects/${project.id}/clarifications`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
  }

  async function approveProblemFrame() {
    if (!project) return;
    const updated = await requestProject(
      `/api/projects/${project.id}/problem-frame/approve`,
      { method: "POST" },
    );
    if (updated) await loadWorkspace(updated.id);
  }

  async function reopenProblemFrame() {
    if (!project) return;
    const updated = await requestProject(
      `/api/projects/${project.id}/problem-frame/reopen`,
      { method: "POST" },
    );
    if (updated) {
      await loadWorkspace(updated.id);
      setViewStage(0);
    }
  }

  async function requestRevision() {
    if (!project || revisionFeedback.trim().length < 3) return;
    const updated = await requestProject(
      `/api/projects/${project.id}/problem-frame/revise`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback: revisionFeedback }),
      },
    );
    if (updated) setRevisionFeedback("");
  }

  async function saveEdit(content: ProblemFrameContent) {
    if (!project) return;
    const updated = await requestProject(
      `/api/projects/${project.id}/problem-frame`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(content),
      },
    );
    if (updated) setEditing(false);
  }

  async function requestEvidence(path: string, init?: RequestInit) {
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(`${apiBase}${path}`, init);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "文献工作流请求失败。");
      }
      const updated: EvidenceReview = await response.json();
      setEvidence(updated);
      return updated;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function startEvidenceReview() {
    if (!project) return;
    await requestEvidence(`/api/projects/${project.id}/evidence`, { method: "POST" });
  }

  async function approveSearchPlan(content: SearchPlanContent) {
    if (!project) return;
    await requestEvidence(`/api/projects/${project.id}/evidence/search-plan/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(content),
    });
  }

  async function reopenSearchPlan() {
    if (!project) return;
    await requestEvidence(`/api/projects/${project.id}/evidence/search-plan/reopen`, {
      method: "POST",
    });
  }

  async function regenerateSearchPlan() {
    if (!project) return;
    await requestEvidence(`/api/projects/${project.id}/evidence/search-plan/regenerate`, {
      method: "POST",
    });
  }

  async function confirmSearchPlan() {
    if (!project) return;
    const updated = await requestEvidence(
      `/api/projects/${project.id}/evidence/search-plan/confirm`,
      { method: "POST" },
    );
    if (updated) await loadWorkspace(project.id);
  }

  async function screenCandidate(
    candidateId: string,
    status: "included" | "excluded",
    reason: string,
  ) {
    if (!project) return;
    await requestEvidence(
      `/api/projects/${project.id}/evidence/candidates/${candidateId}/screen`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, reason }),
      },
    );
  }

  async function uploadEvidenceDocument(candidateId: string, file: File) {
    if (!project) return;
    const body = new FormData();
    body.append("file", file);
    await requestEvidence(
      `/api/projects/${project.id}/evidence/candidates/${candidateId}/document`,
      { method: "POST", body },
    );
  }

  async function reviewEvidenceItem(
    itemId: string,
    content: EvidenceItemContent,
    status: "approved" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    await requestEvidence(
      `/api/projects/${project.id}/evidence/evidence-items/${itemId}`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, status, note: note.trim() || null }),
      },
    );
  }

  async function appraiseEvidenceItem(itemId: string) {
    if (!project) return;
    await requestEvidence(
      `/api/projects/${project.id}/evidence/evidence-items/${itemId}/appraisal`,
      { method: "POST" },
    );
  }

  async function reviewAppraisal(
    appraisalId: string,
    content: EvidenceAppraisalContent,
    status: "approved" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    await requestEvidence(
      `/api/projects/${project.id}/evidence/appraisals/${appraisalId}`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, status, note: note.trim() || null }),
      },
    );
  }

  async function generateSynthesis() {
    if (!project) return;
    await requestEvidence(`/api/projects/${project.id}/evidence/synthesis`, {
      method: "POST",
    });
  }

  async function reviewSynthesis(
    content: EvidenceSynthesisContent,
    status: "approved" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    await requestEvidence(`/api/projects/${project.id}/evidence/synthesis`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, status, note: note.trim() || null }),
    });
  }

  async function requestExperiment(path: string, init?: RequestInit) {
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(`${apiBase}${path}`, init);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "实验设计请求失败。");
      }
      const updated: ExperimentPlan = await response.json();
      setExperimentPlan(updated);
      return updated;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function startExperimentPlan() {
    if (!project) return;
    await requestExperiment(`/api/projects/${project.id}/experiment-plan`, {
      method: "POST",
    });
  }

  async function reviewExperimentPlan(
    content: ExperimentPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    await requestExperiment(`/api/projects/${project.id}/experiment-plan`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, status, note: note.trim() || null }),
    });
  }

  async function requestPreparation(path: string, init?: RequestInit) {
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(`${apiBase}${path}`, init);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "研究执行准备请求失败。");
      }
      const updated: StudyPreparation = await response.json();
      setPreparation(updated);
      return updated;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function calculatePower(request: PowerAnalysisRequest) {
    if (!project) return;
    await requestPreparation(
      `/api/projects/${project.id}/study-preparation/power-analysis`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(request),
      },
    );
  }

  async function reviewPower(status: "approved" | "needs_revision", note: string) {
    if (!project) return;
    await requestPreparation(
      `/api/projects/${project.id}/study-preparation/power-analysis`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, note: note.trim() || null }),
      },
    );
  }

  async function generateDataContract() {
    if (!project) return;
    await requestPreparation(
      `/api/projects/${project.id}/study-preparation/data-contract`,
      { method: "POST" },
    );
  }

  async function reviewDataContract(
    content: DataContractContent,
    status: "approved" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    const updated = await requestPreparation(
      `/api/projects/${project.id}/study-preparation/data-contract`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, status, note: note.trim() || null }),
      },
    );
    if (updated && datasetRegistry) {
      await requestDatasets(`/api/projects/${project.id}/datasets`);
    }
  }

  async function downloadDataTemplate() {
    if (!project) return;
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(
        `${apiBase}/api/projects/${project.id}/study-preparation/template.csv`,
      );
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "数据模板下载失败。");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `human-factors-${project.id}-template.csv`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
    } finally {
      setLoading(false);
    }
  }

  async function requestDatasets(path: string, init?: RequestInit) {
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(`${apiBase}${path}`, init);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "数据集请求失败。");
      }
      const updated: DatasetRegistry = await response.json();
      setDatasetRegistry(updated);
      return updated;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function uploadDataset(file: File) {
    if (!project) return;
    const body = new FormData();
    body.append("file", file);
    await requestDatasets(`/api/projects/${project.id}/datasets`, {
      method: "POST",
      body,
    });
  }

  async function reviewDataset(
    datasetId: string,
    status: "analysis_ready" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    const updated = await requestDatasets(`/api/projects/${project.id}/datasets/${datasetId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, note: note.trim() || null }),
    });
    if (updated && analysisWorkspace) {
      await requestAnalysis(`/api/projects/${project.id}/analysis`);
    }
  }

  async function downloadDatasetSource(dataset: DatasetVersion) {
    if (!project) return;
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(
        `${apiBase}/api/projects/${project.id}/datasets/${dataset.id}/source.csv`,
      );
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "原始数据下载失败。");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `dataset-v${dataset.version}-${dataset.id}.csv`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
    } finally {
      setLoading(false);
    }
  }

  async function requestAnalysis(path: string, init?: RequestInit) {
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(`${apiBase}${path}`, init);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "统计分析请求失败。");
      }
      const updated: AnalysisWorkspace = await response.json();
      setAnalysisWorkspace(updated);
      return updated;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function generateAnalysisPlan() {
    if (!project) return;
    await requestAnalysis(`/api/projects/${project.id}/analysis/plan`, {
      method: "POST",
    });
  }

  async function reviewAnalysisPlan(
    content: AnalysisPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    await requestAnalysis(`/api/projects/${project.id}/analysis/plan`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, status, note: note.trim() || null }),
    });
  }

  async function executeAnalysis() {
    if (!project) return;
    await requestAnalysis(`/api/projects/${project.id}/analysis/run`, {
      method: "POST",
    });
  }

  async function reviewAnalysisResult(
    status: "approved" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    const updated = await requestAnalysis(`/api/projects/${project.id}/analysis/result`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, note: note.trim() || null }),
    });
    if (updated && recommendationReport) {
      await requestRecommendations(`/api/projects/${project.id}/recommendations`);
    }
  }

  async function requestRecommendations(path: string, init?: RequestInit) {
    setLoading(true);
    setError(null);
    try {
      const response = await authorizedFetch(`${apiBase}${path}`, init);
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "人因建议请求失败。");
      }
      const updated: RecommendationReport = await response.json();
      setRecommendationReport(updated);
      return updated;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "发生未知错误");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function generateRecommendations() {
    if (!project) return;
    await requestRecommendations(`/api/projects/${project.id}/recommendations`, {
      method: "POST",
    });
  }

  async function reviewRecommendations(
    content: RecommendationReportContent,
    status: "approved" | "needs_revision",
    note: string,
  ) {
    if (!project) return;
    const updated = await requestRecommendations(`/api/projects/${project.id}/recommendations`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, status, note: note.trim() || null }),
    });
    if (updated) await refreshWorkspaces();
  }

  if (!authReady) {
    return (
      <main className="auth-shell">
        <div className="auth-loading">正在恢复安全会话…</div>
      </main>
    );
  }

  if (!currentUser || !accessToken) {
    return (
      <AuthGate
        apiBase={apiBase}
        apiHealth={apiHealth}
        error={error}
        loading={loading}
        onCheckApi={refreshApiHealth}
        onSubmit={submitAuthentication}
      />
    );
  }

  const currentStep = recommendationReport || analysisWorkspace?.result?.status === "approved"
    ? 4
    : datasetRegistry || preparation?.data_contract?.status === "approved"
    ? 3
    : experimentPlan
    ? 2
    : evidence || project?.stage === "problem_frame_approved"
    ? 1
    : 0;
  const activeStep = viewStage !== null && viewStage <= currentStep ? viewStage : currentStep;
  const isViewingPast = activeStep < currentStep;

  function selectStep(index: number) {
    if (index > currentStep) return;
    setViewStage(index === currentStep ? null : index);
    setEditing(false);
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">HF</span>
          <div>
            <strong>人因研究助手</strong>
            <small>Human Factors Copilot</small>
          </div>
        </div>
        <button className="new-project-button" onClick={startNewProject}>
          <span>＋</span> 新建研究
        </button>
        <ProjectHistory
          projects={projectSummaries}
          activeProjectId={project?.id ?? null}
          loading={loading}
          onOpen={loadWorkspace}
          onDelete={deleteProject}
        />
        <div className="sidebar-footer">
          <div className="account-line">
            <span className="status-dot" />
            <span title={currentUser.email}>{currentUser.email}</span>
          </div>
          <div className="sidebar-footer-actions">
            {currentUser.is_admin && (
              <button
                className={showAdmin ? "ghost-button active" : "ghost-button"}
                onClick={() => setShowAdmin((open) => !open)}
                title="仅管理员可见：备份并导出全部研究数据"
              >
                数据备份
              </button>
            )}
            <button className="ghost-button" onClick={logout}>退出登录</button>
          </div>
        </div>
      </aside>

      <main className="content">
        {error && (
          <div className="error-box floating-error" role="alert">
            <span>{error}</span>
            <div className="error-actions">
              {revisionConflict && project && (
                <button onClick={() => loadWorkspace(project.id)}>重新加载最新项目</button>
              )}
              <button onClick={() => setError(null)} aria-label="关闭提示">关闭</button>
            </div>
          </div>
        )}
        {showAdmin && currentUser.is_admin && (
          <section className="admin-drawer" aria-label="管理员工具">
            <div className="admin-drawer-heading">
              <div>
                <strong>管理员工具 · 数据备份与迁移</strong>
                <p>把全部研究数据（数据库、文献附件、数据集）打包导出，用于备份或迁移服务器。日常研究无需使用。</p>
              </div>
              <button className="ghost-button" onClick={() => setShowAdmin(false)}>关闭</button>
            </div>
            <TaskCenter apiBase={apiBase} accessToken={accessToken} />
          </section>
        )}

        {!project ? (
          <section className="panel intake-panel">
            <div className="panel-heading">
              <div>
                <span className="section-kicker">新建研究</span>
                <h2>描述你正在面对的问题</h2>
                <p className="panel-lead">
                  Agent 会先澄清关键信息，再生成可编辑、可追溯的问题界定。
                </p>
              </div>
            </div>

            <form onSubmit={createProject}>
              <label>
                项目名称
                <input name="name" minLength={2} required placeholder="例如：夜班装配错误研究" />
              </label>
              <label>
                痛点或需求
                <textarea
                  name="pain_point"
                  minLength={10}
                  required
                  rows={5}
                  placeholder="描述观察到的现象，不必急着给出原因……"
                />
              </label>
              <div className="field-grid">
                <label>
                  目标人群
                  <input name="population" required placeholder="例如：装配操作员" />
                </label>
                <label>
                  使用或工作情境
                  <input name="context" required placeholder="例如：夜间装配工位" />
                </label>
              </div>
              <label>
                已知约束 <small>每行一项，可选</small>
                <textarea name="constraints" rows={3} placeholder={"测试不超过 30 分钟\n无法中断生产线"} />
              </label>
              <button className="primary-button" disabled={loading} type="submit">
                {loading ? "工作流运行中…" : "开始问题界定"}
                <span>→</span>
              </button>
            </form>
          </section>
        ) : (
          <>
            <header className="project-header">
              <div>
                <span className="section-kicker">当前研究</span>
                <h1>{project.intake.name}</h1>
                <p>
                  {project.intake.population} · {project.intake.context}
                </p>
              </div>
              <span className={`badge ${project.stage}`}>{stageLabel(project.stage)}</span>
            </header>

            <WorkflowStrip current={currentStep} active={activeStep} onSelect={selectStep} />

            <section className="panel result-panel">
              <div className="panel-heading">
                <div>
                  <span className="section-kicker">
                    阶段 {activeStep + 1} / {stageTitles.length}
                  </span>
                  <h2>{stageTitles[activeStep]}</h2>
                </div>
                {isViewingPast && <span className="badge review-mode">回顾模式</span>}
              </div>

              {isViewingPast && (
                <div className="past-notice">
                  你正在回顾已完成的阶段，
                  <button onClick={() => selectStep(currentStep)}>回到当前阶段</button>
                </div>
              )}

              {activeStep === 0 && (
                <>
                  {project.stage === "clarification_required" && (
                    <ClarificationForm
                      questions={project.clarification_questions}
                      answers={answers}
                      loading={loading}
                      onAnswer={(id, value) =>
                        setAnswers((current) => ({ ...current, [id]: value }))
                      }
                      onSubmit={submitClarifications}
                    />
                  )}

                  {project.problem_frame && !editing && (
                    <ProblemFrameView
                      frame={project.problem_frame}
                      version={project.problem_frame_version}
                    />
                  )}

                  {project.problem_frame && editing && (
                    <ProblemFrameEditor
                      frame={project.problem_frame}
                      loading={loading}
                      onCancel={() => setEditing(false)}
                      onSave={saveEdit}
                    />
                  )}

                  {project.stage === "problem_frame_review" && !editing && (
                    <div className="review-controls">
                      <div className="approval-box">
                        <div>
                          <strong>需要你的专业判断</strong>
                          <p>可以直接编辑、提交修改意见，或批准当前版本。</p>
                        </div>
                        <button disabled={loading} onClick={approveProblemFrame}>
                          批准当前版本
                        </button>
                      </div>
                      <div className="secondary-actions">
                        <button className="secondary-button" onClick={() => setEditing(true)}>
                          直接编辑
                        </button>
                        <textarea
                          value={revisionFeedback}
                          onChange={(event) => setRevisionFeedback(event.target.value)}
                          rows={2}
                          placeholder="说明需要修改的方向，例如：进一步考虑操作经验的混杂影响"
                        />
                        <button
                          className="secondary-button"
                          disabled={loading || revisionFeedback.trim().length < 3}
                          onClick={requestRevision}
                        >
                          根据意见重新生成
                        </button>
                      </div>
                    </div>
                  )}
                  {project.stage === "problem_frame_approved" && !editing && (
                    <div className="reopen-banner">
                      <div>
                        <strong>问题界定第 {project.problem_frame_version} 版已批准</strong>
                        <p>如需修改研究问题或构念，可重新打开；修改后下游产物将自动标记为已过期。</p>
                      </div>
                      <button
                        className="secondary-button"
                        disabled={loading}
                        onClick={reopenProblemFrame}
                      >
                        重新打开修改
                      </button>
                    </div>
                  )}
                </>
              )}

              {activeStep === 1 && (
                <>
                  {evidence?.stale && (
                    <div className="approval-readiness stale-recovery-banner">
                      <div>
                        <strong>问题界定已变更，当前文献证据已过期</strong>
                        <p>
                          {project.stage === "problem_frame_approved"
                            ? "可按新问题重新生成检索策略，或确认沿用现有检索策略（已有筛选与 PDF 会保留）。"
                            : "请先在阶段 1 完成问题界定的修改并重新批准，再恢复文献阶段。"}
                        </p>
                      </div>
                      {project.stage === "problem_frame_approved" && (
                        <div className="stale-recovery-actions">
                          <button disabled={loading} onClick={regenerateSearchPlan}>
                            按新问题重新生成策略
                          </button>
                          <button
                            className="secondary-button"
                            disabled={loading}
                            onClick={confirmSearchPlan}
                          >
                            确认沿用现有策略
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {!evidence && project.stage === "problem_frame_approved" && (
                    <div className="success-box evidence-entry">
                      <span>
                        问题界定第 {project.problem_frame_version} 版已批准，可以进入文献证据阶段。
                      </span>
                      <button disabled={loading} onClick={startEvidenceReview}>
                        生成文献检索策略
                      </button>
                    </div>
                  )}

                  {evidence?.stage === "search_plan_review" && (
                    <SearchPlanEditor
                      key={evidence.search_plan.generation.generated_at}
                      plan={evidence.search_plan}
                      loading={loading}
                      onApprove={approveSearchPlan}
                    />
                  )}

                  {evidence?.stage === "screening" && (
                    <LiteratureScreening
                      candidates={evidence.candidates}
                      documents={evidence.documents}
                      evidenceItems={evidence.evidence_items}
                      appraisals={evidence.appraisals}
                      synthesis={evidence.synthesis}
                      loading={loading}
                      onReopenSearchPlan={reopenSearchPlan}
                      onScreen={screenCandidate}
                      onUpload={uploadEvidenceDocument}
                      onReview={reviewEvidenceItem}
                      onAppraise={appraiseEvidenceItem}
                      onReviewAppraisal={reviewAppraisal}
                      onGenerateSynthesis={generateSynthesis}
                      onReviewSynthesis={reviewSynthesis}
                    />
                  )}

                  {evidence?.synthesis?.status === "approved" && !experimentPlan && (
                    <div className="experiment-entry">
                      <div>
                        <strong>证据综合已批准</strong>
                        <p>可以生成带证据引用、功效分析输入和人工审批的实验方案草案。</p>
                      </div>
                      <button disabled={loading} onClick={startExperimentPlan}>
                        生成实验方案
                      </button>
                    </div>
                  )}
                </>
              )}

              {activeStep === 2 && (
                <>
                  {experimentPlan && evidence?.synthesis && (
                    <ExperimentPlanEditor
                      plan={experimentPlan}
                      matrix={evidence.synthesis.matrix}
                      loading={loading}
                      onReview={reviewExperimentPlan}
                      onRegenerate={startExperimentPlan}
                    />
                  )}

                  {experimentPlan?.status === "approved" && (
                    <StudyPreparationPanel
                      experimentPlan={experimentPlan}
                      preparation={preparation}
                      loading={loading}
                      onCalculatePower={calculatePower}
                      onReviewPower={reviewPower}
                      onGenerateContract={generateDataContract}
                      onReviewContract={reviewDataContract}
                      onDownloadTemplate={downloadDataTemplate}
                    />
                  )}
                </>
              )}

              {activeStep === 3 && (
                <>
                  {preparation?.data_contract?.status === "approved" && (
                    <DatasetPanel
                      registry={datasetRegistry}
                      loading={loading}
                      onUpload={uploadDataset}
                      onReview={reviewDataset}
                      onDownload={downloadDatasetSource}
                    />
                  )}

                  {datasetRegistry?.active_dataset_id && preparation?.data_contract && (
                    <AnalysisPanel
                      workspace={analysisWorkspace}
                      contract={preparation.data_contract}
                      loading={loading}
                      onGenerate={generateAnalysisPlan}
                      onReviewPlan={reviewAnalysisPlan}
                      onExecute={executeAnalysis}
                      onReviewResult={reviewAnalysisResult}
                    />
                  )}
                </>
              )}

              {activeStep === 4 && (
                <>
                  <RecommendationPanel
                    report={recommendationReport}
                    loading={loading}
                    onGenerate={generateRecommendations}
                    onReview={reviewRecommendations}
                  />

                  {recommendationReport?.status === "approved" && (
                    <section className="decision-package">
                      <div>
                        <span className="section-kicker">可审计交付物</span>
                        <h3>导出研究决策包</h3>
                        <p>包含证据、实验、数据版本、统计结果、人因建议与审计清单。</p>
                      </div>
                      <div className="decision-package-actions">
                        <button disabled={exporting} onClick={() => downloadDecisionPackage("docx")}>
                          {exporting ? "导出中…" : "DOCX"}
                        </button>
                        <button disabled={exporting} onClick={() => downloadDecisionPackage("pdf")}>
                          PDF
                        </button>
                        <button disabled={exporting} onClick={() => downloadDecisionPackage("json")}>
                          JSON
                        </button>
                      </div>
                    </section>
                  )}
                </>
              )}

              <nav className="stage-nav" aria-label="阶段切换">
                <button
                  className="secondary-button"
                  disabled={activeStep === 0}
                  onClick={() => selectStep(activeStep - 1)}
                >
                  ← 上一阶段：{stageTitles[Math.max(activeStep - 1, 0)]}
                </button>
                <button
                  className="secondary-button"
                  disabled={activeStep >= currentStep}
                  onClick={() => selectStep(activeStep + 1)}
                >
                  下一阶段：{stageTitles[Math.min(activeStep + 1, stageTitles.length - 1)]} →
                </button>
              </nav>
            </section>
          </>
        )}

      </main>
    </div>
  );
}

function AuthGate({
  apiBase,
  apiHealth,
  loading,
  error,
  onCheckApi,
  onSubmit,
}: {
  apiBase: string;
  apiHealth: ApiHealthStatus;
  loading: boolean;
  error: string | null;
  onCheckApi: () => Promise<void>;
  onSubmit: (
    mode: "register" | "login",
    email: string,
    password: string,
  ) => Promise<void>;
}) {
  const [mode, setMode] = useState<"register" | "login">("login");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await onSubmit(
      mode,
      String(form.get("email") ?? ""),
      String(form.get("password") ?? ""),
    );
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <div className="auth-intro">
          <span className="eyebrow">HUMAN FACTORS RESEARCH COPILOT</span>
          <h1>你的研究证据，属于你的安全工作区。</h1>
          <p>登录后继续历史项目，或创建首个本地账户接管升级前的研究记录。</p>
          <div className="auth-assurance">
            <span>本地密码摘要</span>
            <span>隔离项目权限</span>
            <span>可撤销会话</span>
          </div>
        </div>
        <div className="auth-form-panel">
          <div className={`api-health ${apiHealth}`} role="status">
            <span className="api-health-dot" />
            <div>
              <strong>
                {apiHealth === "checking"
                  ? "正在检查后端"
                  : apiHealth === "online"
                    ? "后端已连接"
                    : "后端不可达"}
              </strong>
              <small>{apiBase}</small>
            </div>
            {apiHealth === "offline" && (
              <button disabled={loading} onClick={() => void onCheckApi()} type="button">
                重新检查
              </button>
            )}
          </div>
          <span className="section-kicker">{mode === "login" ? "账户登录" : "创建账户"}</span>
          <h2>{mode === "login" ? "回到研究工作台" : "建立个人研究空间"}</h2>
          <form onSubmit={submit}>
            <label>
              邮箱
              <input
                autoComplete="email"
                name="email"
                placeholder="researcher@example.com"
                required
                type="email"
              />
            </label>
            <label>
              密码 <small>至少 12 个字符</small>
              <input
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                minLength={12}
                name="password"
                required
                type="password"
              />
            </label>
            <button className="primary-button" disabled={loading} type="submit">
              {loading ? "正在验证…" : mode === "login" ? "安全登录" : "创建并进入"}
              <span>→</span>
            </button>
          </form>
          {error && <div className="error-box">{error}</div>}
          <button
            className="auth-mode-switch"
            onClick={() => setMode((current) => current === "login" ? "register" : "login")}
            type="button"
          >
            {mode === "login" ? "首次使用？创建本地账户" : "已有账户？返回登录"}
          </button>
        </div>
      </section>
    </main>
  );
}

const stageTitles = ["问题界定", "文献证据", "实验设计", "数据分析", "人因建议"];

function ProjectHistory({
  projects,
  activeProjectId,
  loading,
  onOpen,
  onDelete,
}: {
  projects: ProjectSummary[];
  activeProjectId: string | null;
  loading: boolean;
  onOpen: (projectId: string) => Promise<void>;
  onDelete: (project: ProjectSummary) => Promise<void>;
}) {
  return (
    <section className="project-history" aria-label="历史研究项目">
      <div className="project-history-heading">
        <span>我的研究</span>
        <small>{projects.length}</small>
      </div>
      {projects.length === 0 ? (
        <p className="project-history-empty">还没有项目。创建第一个研究，之后可随时回到这里继续。</p>
      ) : (
        <ul className="project-history-list">
          {projects.map((item) => {
            const active = item.id === activeProjectId;
            return (
              <li className={active ? "project-card active" : "project-card"} key={item.id}>
                <button
                  className="project-open"
                  disabled={loading || active}
                  onClick={() => onOpen(item.id)}
                  aria-current={active ? "true" : undefined}
                >
                  <strong>{item.name}</strong>
                  <span className="project-step">{item.current_step}</span>
                  <span className="project-progress" aria-label={`完成度 ${item.completion_percent}%`}>
                    <span style={{ width: `${item.completion_percent}%` }} />
                  </span>
                  <small>{new Date(item.updated_at).toLocaleString("zh-CN")}</small>
                </button>
                <button
                  className="project-delete"
                  disabled={loading}
                  onClick={() => onDelete(item)}
                  aria-label={`删除项目 ${item.name}`}
                  title="删除项目"
                >
                  删除
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function WorkflowStrip({
  current,
  active,
  onSelect,
}: {
  current: number;
  active: number;
  onSelect: (index: number) => void;
}) {
  return (
    <nav className="workflow-strip" aria-label="研究工作流">
      {stageTitles.map((label, index) => {
        const reachable = index <= current;
        const state =
          index === active ? "active" : index < current ? "done" : reachable ? "current" : "locked";
        return (
          <button
            className={`workflow-step ${state}`}
            disabled={!reachable}
            key={label}
            onClick={() => onSelect(index)}
            aria-current={index === active ? "step" : undefined}
          >
            <span>{index < current ? "✓" : String(index + 1).padStart(2, "0")}</span>
            {label}
          </button>
        );
      })}
    </nav>
  );
}

function ClarificationForm({
  questions,
  answers,
  loading,
  onAnswer,
  onSubmit,
}: {
  questions: ClarificationQuestion[];
  answers: Record<string, string>;
  loading: boolean;
  onAnswer: (id: string, value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <form className="clarification-form" onSubmit={onSubmit}>
      <div className="form-intro">
        <span>Agent 发现了 {questions.length} 个关键信息缺口</span>
        <p>这些回答会进入项目记录，并直接影响研究问题和指标选择。</p>
      </div>
      {questions.map((question, index) => (
        <label className="question-card" key={question.id}>
          <span className="question-number">0{index + 1}</span>
          <span>{question.prompt}</span>
          <small>{question.rationale}</small>
          <textarea
            required
            rows={3}
            value={answers[question.id] ?? ""}
            onChange={(event) => onAnswer(question.id, event.target.value)}
            placeholder="输入你目前掌握的信息；不确定时也可以明确说明。"
          />
        </label>
      ))}
      <button className="primary-button" disabled={loading} type="submit">
        {loading ? "正在生成问题界定…" : "提交回答并生成草案"}
        <span>→</span>
      </button>
    </form>
  );
}

function ProblemFrameView({ frame, version }: { frame: ProblemFrame; version: number }) {
  return (
    <div className="artifact">
      <div className="artifact-meta">
        <span>版本 {version}</span>
        <span>
          {frame.generation.generator === "human"
            ? "人工编辑"
            : frame.generation.model ?? "本地规则"}
        </span>
        <span>提示版本 {frame.generation.prompt_version}</span>
      </div>
      <div className="research-question">
        <span>研究问题</span>
        <p>{frame.research_question}</p>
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
  frame: ProblemFrame;
  loading: boolean;
  onCancel: () => void;
  onSave: (content: ProblemFrameContent) => void;
}) {
  const [content, setContent] = useState<ProblemFrameContent>({
    research_question: frame.research_question,
    human_factors_constructs: frame.human_factors_constructs,
    candidate_outcomes: frame.candidate_outcomes,
    assumptions: frame.assumptions,
    uncertainties: frame.uncertainties,
  });

  function updateList(field: keyof Omit<ProblemFrameContent, "research_question">, value: string) {
    setContent((current) => ({
      ...current,
      [field]: value.split("\n").map((item) => item.trim()).filter(Boolean),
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
            setContent((current) => ({ ...current, research_question: event.target.value }))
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
        <button className="secondary-button" onClick={onCancel}>取消</button>
        <button className="primary-button compact" disabled={loading} onClick={() => onSave(content)}>
          保存为新版本
        </button>
      </div>
    </div>
  );
}

function SearchPlanEditor({
  plan,
  loading,
  onApprove,
}: {
  plan: SearchPlan;
  loading: boolean;
  onApprove: (content: SearchPlanContent) => void;
}) {
  const [content, setContent] = useState<SearchPlanContent>({
    query: plan.query,
    keywords: plan.keywords,
    inclusion_criteria: plan.inclusion_criteria,
    exclusion_criteria: plan.exclusion_criteria,
    from_year: plan.from_year,
    until_year: plan.until_year,
    max_results: plan.max_results,
  });

  function updateList(
    field: "keywords" | "inclusion_criteria" | "exclusion_criteria",
    value: string,
  ) {
    setContent((current) => ({
      ...current,
      [field]: value.split("\n").map((item) => item.trim()).filter(Boolean),
    }));
  }

  return (
    <div className="search-plan-editor">
      <div className="form-intro">
        <span>检索策略需要确认</span>
        <p>关键词将发送到 Crossref。确认前可以修改检索式、年份和筛选标准。</p>
      </div>
      <label>
        英文检索式
        <textarea
          rows={4}
          value={content.query}
          onChange={(event) =>
            setContent((current) => ({ ...current, query: event.target.value }))
          }
        />
      </label>
      <label>
        关键词 <small>每行一项</small>
        <textarea
          rows={5}
          value={content.keywords.join("\n")}
          onChange={(event) => updateList("keywords", event.target.value)}
        />
      </label>
      <div className="field-grid">
        <label>
          起始年份
          <input
            type="number"
            min={1900}
            max={2100}
            value={content.from_year ?? ""}
            onChange={(event) =>
              setContent((current) => ({
                ...current,
                from_year: event.target.value ? Number(event.target.value) : null,
              }))
            }
          />
        </label>
        <label>
          截止年份
          <input
            type="number"
            min={1900}
            max={2100}
            value={content.until_year ?? ""}
            onChange={(event) =>
              setContent((current) => ({
                ...current,
                until_year: event.target.value ? Number(event.target.value) : null,
              }))
            }
          />
        </label>
      </div>
      <label>
        纳入标准 <small>每行一项</small>
        <textarea
          rows={5}
          value={content.inclusion_criteria.join("\n")}
          onChange={(event) => updateList("inclusion_criteria", event.target.value)}
        />
      </label>
      <label>
        排除标准 <small>每行一项</small>
        <textarea
          rows={5}
          value={content.exclusion_criteria.join("\n")}
          onChange={(event) => updateList("exclusion_criteria", event.target.value)}
        />
      </label>
      <label>
        最大候选数量
        <input
          type="number"
          min={5}
          max={50}
          value={content.max_results}
          onChange={(event) =>
            setContent((current) => ({
              ...current,
              max_results: Number(event.target.value),
            }))
          }
        />
      </label>
      <button
        className="primary-button"
        disabled={loading}
        onClick={() => onApprove(content)}
      >
        {loading ? "正在检索 Crossref…" : "确认策略并检索文献"}
        <span>→</span>
      </button>
    </div>
  );
}

function LiteratureScreening({
  candidates,
  documents,
  evidenceItems,
  appraisals,
  synthesis,
  loading,
  onReopenSearchPlan,
  onScreen,
  onUpload,
  onReview,
  onAppraise,
  onReviewAppraisal,
  onGenerateSynthesis,
  onReviewSynthesis,
}: {
  candidates: LiteratureCandidate[];
  documents: EvidenceDocument[];
  evidenceItems: EvidenceItem[];
  appraisals: EvidenceAppraisal[];
  synthesis: EvidenceSynthesis | null;
  loading: boolean;
  onReopenSearchPlan: () => void;
  onScreen: (
    candidateId: string,
    status: "included" | "excluded",
    reason: string,
  ) => void;
  onUpload: (candidateId: string, file: File) => void;
  onReview: (
    itemId: string,
    content: EvidenceItemContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onAppraise: (itemId: string) => void;
  onReviewAppraisal: (
    appraisalId: string,
    content: EvidenceAppraisalContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onGenerateSynthesis: () => void;
  onReviewSynthesis: (
    content: EvidenceSynthesisContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
}) {
  const included = candidates.filter((item) => item.screening_status === "included").length;
  const excluded = candidates.filter((item) => item.screening_status === "excluded").length;
  const approvedItems = evidenceItems.filter((item) => item.status === "approved");
  const readyForSynthesis = approvedItems.length > 0 && approvedItems.every((item) =>
    appraisals.some(
      (appraisal) => appraisal.evidence_item_id === item.id && appraisal.status === "approved",
    ),
  );
  return (
    <div className="screening-board">
      <div className="screening-summary">
        <span>候选 {candidates.length}</span>
        <span className="included">已纳入 {included}</span>
        <span className="excluded">已排除 {excluded}</span>
        <button
          className="secondary-button screening-research-button"
          disabled={loading}
          onClick={onReopenSearchPlan}
        >
          修改检索策略并重搜
        </button>
      </div>
      {candidates.length === 0 && (
        <div className="empty-state compact-empty">
          <h3>没有找到候选文献</h3>
          <p>可以点击右上角「修改检索策略并重搜」，调整关键词或年份后重新检索。</p>
        </div>
      )}
      <div className="candidate-list">
        {candidates.map((candidate) => (
          <CandidateCard
            candidate={candidate}
            document={documents.find((item) => item.candidate_id === candidate.id)}
            evidenceItem={evidenceItems.find((item) => item.candidate_id === candidate.id)}
            appraisal={appraisals.find((item) =>
              item.evidence_item_id === evidenceItems.find(
                (evidenceItem) => evidenceItem.candidate_id === candidate.id,
              )?.id
            )}
            loading={loading}
            onScreen={onScreen}
            onUpload={onUpload}
            onReview={onReview}
            onAppraise={onAppraise}
            onReviewAppraisal={onReviewAppraisal}
            key={candidate.id}
          />
        ))}
      </div>
      {readyForSynthesis && !synthesis && (
        <div className="synthesis-entry">
          <div>
            <strong>所有可用证据均已完成质量评价</strong>
            <p>现在可以建立跨文献矩阵并生成待审核的叙述性综合。</p>
          </div>
          <button disabled={loading} onClick={onGenerateSynthesis}>
            生成证据矩阵与综合
          </button>
        </div>
      )}
      {synthesis?.status === "needs_revision" && (
        <div className="synthesis-entry">
          <div>
            <strong>综合已标记为需修订</strong>
            <p>可调整证据或评价后，重新生成矩阵与叙述性综合。</p>
          </div>
          <button disabled={loading} onClick={onGenerateSynthesis}>
            重新生成综合
          </button>
        </div>
      )}
      {synthesis && (
        <EvidenceSynthesisEditor
          key={synthesis.id}
          synthesis={synthesis}
          loading={loading}
          onReview={onReviewSynthesis}
        />
      )}
    </div>
  );
}

function CandidateCard({
  candidate,
  document,
  evidenceItem,
  appraisal,
  loading,
  onScreen,
  onUpload,
  onReview,
  onAppraise,
  onReviewAppraisal,
}: {
  candidate: LiteratureCandidate;
  document?: EvidenceDocument;
  evidenceItem?: EvidenceItem;
  appraisal?: EvidenceAppraisal;
  loading: boolean;
  onScreen: (
    candidateId: string,
    status: "included" | "excluded",
    reason: string,
  ) => void;
  onUpload: (candidateId: string, file: File) => void;
  onReview: (
    itemId: string,
    content: EvidenceItemContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onAppraise: (itemId: string) => void;
  onReviewAppraisal: (
    appraisalId: string,
    content: EvidenceAppraisalContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
}) {
  const [reason, setReason] = useState(candidate.screening_reason ?? "");
  const [file, setFile] = useState<File | null>(null);
  return (
    <article className={`candidate-card ${candidate.screening_status}`}>
      <div className="candidate-meta">
        <span>{candidate.publication_year ?? "年份未知"}</span>
        <span>{candidate.venue ?? candidate.work_type ?? "来源未知"}</span>
        {candidate.doi && <span>DOI {candidate.doi}</span>}
      </div>
      <h3>{candidate.title}</h3>
      <p>{candidate.authors.length ? candidate.authors.join("、") : "作者信息缺失"}</p>
      <a href={candidate.url} target="_blank" rel="noreferrer">查看来源 ↗</a>
      <textarea
        rows={2}
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        placeholder="记录纳入或排除理由"
      />
      <div className="candidate-actions">
        <button
          disabled={loading || reason.trim().length < 3}
          onClick={() => onScreen(candidate.id, "excluded", reason)}
        >
          排除
        </button>
        <button
          className="include-button"
          disabled={loading || reason.trim().length < 3}
          onClick={() => onScreen(candidate.id, "included", reason)}
        >
          纳入
        </button>
      </div>
      {candidate.screening_status === "included" && !document && (
        <div className="pdf-upload">
          <div>
            <strong>上传研究全文</strong>
            <small>仅支持包含可选择文字的 PDF，最大 25 MB。</small>
          </div>
          <input
            type="file"
            accept="application/pdf,.pdf"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
          <button
            disabled={loading || !file}
            onClick={() => file && onUpload(candidate.id, file)}
          >
            {loading ? "正在提取…" : "上传并提取证据"}
          </button>
        </div>
      )}
      {document && (
        <div className="document-meta">
          <span>PDF 已导入</span>
          <strong>{document.filename}</strong>
          <small>{document.page_count} 页 · {(document.byte_size / 1024).toFixed(1)} KB</small>
        </div>
      )}
      {evidenceItem && (
        <EvidenceItemEditor
          item={evidenceItem}
          loading={loading}
          onReview={onReview}
        />
      )}
      {evidenceItem?.status === "approved" && !appraisal && (
        <div className="appraisal-entry">
          <div>
            <strong>下一步：研究质量评价</strong>
            <small>生成评价草案后，需要人工判断设计、样本、测量和偏倚风险。</small>
          </div>
          <button disabled={loading} onClick={() => onAppraise(evidenceItem.id)}>
            生成评价草案
          </button>
        </div>
      )}
      {appraisal && (
        <EvidenceAppraisalEditor
          appraisal={appraisal}
          loading={loading}
          onReview={onReviewAppraisal}
        />
      )}
    </article>
  );
}

function EvidenceItemEditor({
  item,
  loading,
  onReview,
}: {
  item: EvidenceItem;
  loading: boolean;
  onReview: (
    itemId: string,
    content: EvidenceItemContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
}) {
  const [content, setContent] = useState<EvidenceItemContent>({
    research_questions: item.research_questions,
    study_design: item.study_design,
    participants: item.participants,
    sample_size: item.sample_size,
    task_context: item.task_context,
    independent_variables: item.independent_variables,
    dependent_variables: item.dependent_variables,
    control_variables: item.control_variables,
    measures: item.measures,
    statistical_methods: item.statistical_methods,
    key_findings: item.key_findings,
    effect_sizes: item.effect_sizes,
    limitations: item.limitations,
    source_excerpts: item.source_excerpts,
  });
  const [note, setNote] = useState(item.reviewer_note ?? "");

  const listFields = [
    ["research_questions", "研究问题或假设"],
    ["independent_variables", "自变量"],
    ["dependent_variables", "因变量"],
    ["control_variables", "控制变量"],
    ["measures", "测量工具与量表"],
    ["statistical_methods", "统计方法"],
    ["key_findings", "关键结果"],
    ["effect_sizes", "效应量"],
    ["limitations", "研究局限"],
  ] as const;

  function updateList(field: typeof listFields[number][0], value: string) {
    setContent((current) => ({
      ...current,
      [field]: value.split("\n").map((entry) => entry.trim()).filter(Boolean),
    }));
  }

  return (
    <div className="evidence-item-editor">
      <div className="evidence-item-heading">
        <div>
          <strong>结构化证据</strong>
          <small>
            {item.generation.generator === "human"
              ? "人工复核版本"
              : item.generation.model ?? "本地保守提取"}
          </small>
        </div>
        <span className={`evidence-status ${item.status}`}>
          {item.status === "approved" ? "已批准" : item.status === "needs_revision" ? "需修订" : "待复核"}
        </span>
      </div>
      <div className="field-grid">
        <label>
          研究设计
          <input
            value={content.study_design ?? ""}
            onChange={(event) => setContent((current) => ({ ...current, study_design: event.target.value || null }))}
          />
        </label>
        <label>
          样本量
          <input
            type="number"
            min={1}
            value={content.sample_size ?? ""}
            onChange={(event) => setContent((current) => ({
              ...current,
              sample_size: event.target.value ? Number(event.target.value) : null,
            }))}
          />
        </label>
      </div>
      <label>
        参与者
        <input
          value={content.participants ?? ""}
          onChange={(event) => setContent((current) => ({ ...current, participants: event.target.value || null }))}
        />
      </label>
      <label>
        任务与场景
        <textarea
          rows={2}
          value={content.task_context ?? ""}
          onChange={(event) => setContent((current) => ({ ...current, task_context: event.target.value || null }))}
        />
      </label>
      {listFields.map(([field, label]) => (
        <label key={field}>
          {label} <small>每行一项</small>
          <textarea
            rows={3}
            value={content[field].join("\n")}
            onChange={(event) => updateList(field, event.target.value)}
          />
        </label>
      ))}
      <div className="source-excerpts">
        <strong>原文依据</strong>
        {content.source_excerpts.map((excerpt, index) => (
          <blockquote key={`${excerpt.page_number}-${index}`}>
            <span>第 {excerpt.page_number} 页 · {excerpt.relevance}</span>
            {excerpt.text}
          </blockquote>
        ))}
      </div>
      <label>
        复核备注
        <textarea
          rows={2}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder="记录人工修订或仍需确认的问题"
        />
      </label>
      <div className="evidence-review-actions">
        <button
          title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3}
          onClick={() => onReview(item.id, content, "needs_revision", note)}
        >
          标记需修订
        </button>
        <button
          className="approve-evidence"
          disabled={loading}
          onClick={() => onReview(item.id, content, "approved", note)}
        >
          批准为可用证据
        </button>
      </div>
    </div>
  );
}

function EvidenceAppraisalEditor({
  appraisal,
  loading,
  onReview,
}: {
  appraisal: EvidenceAppraisal;
  loading: boolean;
  onReview: (
    appraisalId: string,
    content: EvidenceAppraisalContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
}) {
  const [content, setContent] = useState<EvidenceAppraisalContent>({
    design_appropriateness: appraisal.design_appropriateness,
    sample_adequacy: appraisal.sample_adequacy,
    measurement_validity: appraisal.measurement_validity,
    analysis_adequacy: appraisal.analysis_adequacy,
    bias_risk: appraisal.bias_risk,
    directness: appraisal.directness,
    overall_confidence: appraisal.overall_confidence,
    strengths: appraisal.strengths,
    concerns: appraisal.concerns,
  });
  const [note, setNote] = useState(appraisal.reviewer_note ?? "");
  const domains = [
    ["design_appropriateness", "研究设计适切性"],
    ["sample_adequacy", "样本充分性"],
    ["measurement_validity", "测量有效性"],
    ["analysis_adequacy", "统计分析适切性"],
    ["bias_risk", "偏倚风险"],
    ["directness", "对当前问题的直接性"],
  ] as const;

  function updateJudgment(
    field: typeof domains[number][0],
    patch: Partial<AppraisalJudgment>,
  ) {
    setContent((current) => ({
      ...current,
      [field]: { ...current[field], ...patch },
    }));
  }

  return (
    <div className="appraisal-editor">
      <div className="evidence-item-heading">
        <div>
          <strong>研究质量评价</strong>
          <small>辅助评价草案，不等同于正式 GRADE 或 RoB 2 评价</small>
        </div>
        <span className={`evidence-status ${appraisal.status}`}>
          {reviewStatusLabel(appraisal.status)}
        </span>
      </div>
      <div className="appraisal-domains">
        {domains.map(([field, label]) => (
          <div className="appraisal-domain" key={field}>
            <label>
              {label}
              <select
                value={content[field].concern}
                onChange={(event) => updateJudgment(field, {
                  concern: event.target.value as AppraisalConcern,
                })}
              >
                <option value="low">低关注</option>
                <option value="some_concerns">存在一些关注</option>
                <option value="high">高关注</option>
                <option value="unclear">信息不足</option>
              </select>
            </label>
            <textarea
              rows={2}
              value={content[field].rationale}
              onChange={(event) => updateJudgment(field, { rationale: event.target.value })}
            />
          </div>
        ))}
      </div>
      <label>
        单篇研究总体可信度
        <select
          value={content.overall_confidence}
          onChange={(event) => setContent((current) => ({
            ...current,
            overall_confidence: event.target.value as AppraisalConfidence,
          }))}
        >
          <option value="high">高</option>
          <option value="moderate">中等</option>
          <option value="low">低</option>
          <option value="unclear">信息不足</option>
        </select>
      </label>
      {(["strengths", "concerns"] as const).map((field) => (
        <label key={field}>
          {field === "strengths" ? "主要优势" : "主要关注"} <small>每行一项</small>
          <textarea
            rows={3}
            value={content[field].join("\n")}
            onChange={(event) => setContent((current) => ({
              ...current,
              [field]: event.target.value.split("\n").map((item) => item.trim()).filter(Boolean),
            }))}
          />
        </label>
      ))}
      <label>
        评价复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="evidence-review-actions">
        <button
          title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3}
          onClick={() => onReview(appraisal.id, content, "needs_revision", note)}
        >
          标记需修订
        </button>
        <button
          className="approve-evidence"
          disabled={loading}
          onClick={() => onReview(appraisal.id, content, "approved", note)}
        >
          批准质量评价
        </button>
      </div>
    </div>
  );
}

function EvidenceSynthesisEditor({
  synthesis,
  loading,
  onReview,
}: {
  synthesis: EvidenceSynthesis;
  loading: boolean;
  onReview: (
    content: EvidenceSynthesisContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
}) {
  const [content, setContent] = useState<EvidenceSynthesisContent>({
    matrix: synthesis.matrix,
    consistent_findings: synthesis.consistent_findings,
    conflicting_findings: synthesis.conflicting_findings,
    evidence_gaps: synthesis.evidence_gaps,
    transferability_notes: synthesis.transferability_notes,
    cautions: synthesis.cautions,
  });
  const [note, setNote] = useState(synthesis.reviewer_note ?? "");

  function updateClaim(
    group: "consistent_findings" | "conflicting_findings",
    index: number,
    patch: Partial<SynthesisClaim>,
  ) {
    setContent((current) => ({
      ...current,
      [group]: current[group].map((claim, claimIndex) =>
        claimIndex === index ? { ...claim, ...patch } : claim
      ),
    }));
  }

  function addClaim(group: "consistent_findings" | "conflicting_findings") {
    if (content.matrix.length < 2) return;
    setContent((current) => ({
      ...current,
      [group]: [
        ...current[group],
        {
          statement: "",
          evidence_item_ids: current.matrix.slice(0, 2).map((row) => row.evidence_item_id),
          confidence: "unclear" as const,
          rationale: "",
        },
      ],
    }));
  }

  function removeClaim(
    group: "consistent_findings" | "conflicting_findings",
    index: number,
  ) {
    setContent((current) => ({
      ...current,
      [group]: current[group].filter((_, claimIndex) => claimIndex !== index),
    }));
  }

  const claimsValid = [
    ...content.consistent_findings,
    ...content.conflicting_findings,
  ].every((claim) =>
    claim.statement.trim().length >= 3
    && claim.rationale.trim().length >= 3
    && new Set(claim.evidence_item_ids).size >= 2
  );

  return (
    <section className="synthesis-editor">
      <div className="evidence-item-heading">
        <div>
          <span className="section-kicker">跨文献综合</span>
          <h3>证据矩阵与综合判断</h3>
        </div>
        <span className={`evidence-status ${synthesis.status}`}>
          {reviewStatusLabel(synthesis.status)}
        </span>
      </div>
      <div className="matrix-scroll">
        <table className="evidence-matrix">
          <thead>
            <tr>
              <th>文献</th>
              <th>人群与场景</th>
              <th>设计与样本</th>
              <th>变量/干预</th>
              <th>结果与测量</th>
              <th>发现与效应量</th>
              <th>可信度</th>
            </tr>
          </thead>
          <tbody>
            {content.matrix.map((row) => (
              <tr key={row.evidence_item_id}>
                <td>{row.citation}</td>
                <td>{row.population_and_context}</td>
                <td>{row.design_and_sample}</td>
                <td>{row.exposures_or_interventions.join("；") || "未报告"}</td>
                <td>{row.outcomes_and_measures.join("；") || "未报告"}</td>
                <td>{row.findings_and_effects.join("；") || "未报告"}</td>
                <td>{confidenceLabel(row.appraisal_confidence)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(["consistent_findings", "conflicting_findings"] as const).map((group) => (
        <div className="synthesis-claims" key={group}>
          <div className="synthesis-claim-heading">
            <strong>{group === "consistent_findings" ? "一致发现" : "冲突发现"}</strong>
            <button
              disabled={content.matrix.length < 2}
              onClick={() => addClaim(group)}
            >
              添加结论
            </button>
          </div>
          {content[group].length === 0 && <small>当前没有形成该类跨研究结论。</small>}
          {content[group].map((claim, index) => (
            <div className="synthesis-claim" key={`${group}-${index}`}>
              <textarea
                rows={2}
                value={claim.statement}
                onChange={(event) => updateClaim(group, index, { statement: event.target.value })}
              />
              <textarea
                rows={2}
                value={claim.rationale}
                onChange={(event) => updateClaim(group, index, { rationale: event.target.value })}
              />
              <select
                value={claim.confidence}
                onChange={(event) => updateClaim(group, index, {
                  confidence: event.target.value as AppraisalConfidence,
                })}
              >
                <option value="high">高可信度</option>
                <option value="moderate">中等可信度</option>
                <option value="low">低可信度</option>
                <option value="unclear">信息不足</option>
              </select>
              <button className="remove-claim" onClick={() => removeClaim(group, index)}>
                删除
              </button>
              <div className="claim-references">
                <span>支持该结论的证据（至少两项）</span>
                {content.matrix.map((row) => {
                  const checked = claim.evidence_item_ids.includes(row.evidence_item_id);
                  return (
                    <label key={row.evidence_item_id}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => updateClaim(group, index, {
                          evidence_item_ids: checked
                            ? claim.evidence_item_ids.filter((id) => id !== row.evidence_item_id)
                            : [...claim.evidence_item_ids, row.evidence_item_id],
                        })}
                      />
                      {row.citation}
                    </label>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      ))}
      {([
        ["evidence_gaps", "证据缺口"],
        ["transferability_notes", "适用性与迁移说明"],
        ["cautions", "使用警示"],
      ] as const).map(([field, label]) => (
        <label key={field}>
          {label} <small>每行一项</small>
          <textarea
            rows={4}
            value={content[field].join("\n")}
            onChange={(event) => setContent((current) => ({
              ...current,
              [field]: event.target.value.split("\n").map((item) => item.trim()).filter(Boolean),
            }))}
          />
        </label>
      ))}
      <label>
        综合复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="evidence-review-actions">
        <button
          title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3}
          onClick={() => onReview(content, "needs_revision", note)}
        >
          标记需修订
        </button>
        <button
          className="approve-evidence"
          disabled={loading || !claimsValid}
          onClick={() => onReview(content, "approved", note)}
        >
          批准证据综合
        </button>
      </div>
    </section>
  );
}

function reviewStatusLabel(status: ReviewStatus) {
  return status === "approved" ? "已批准" : status === "needs_revision" ? "需修订" : "待复核";
}

function confidenceLabel(confidence: AppraisalConfidence) {
  return {
    high: "高",
    moderate: "中等",
    low: "低",
    unclear: "信息不足",
  }[confidence];
}

function ExperimentPlanEditor({
  plan,
  matrix,
  loading,
  onReview,
  onRegenerate,
}: {
  plan: ExperimentPlan;
  matrix: EvidenceMatrixRow[];
  loading: boolean;
  onReview: (
    content: ExperimentPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onRegenerate: () => void;
}) {
  const [content, setContent] = useState<ExperimentPlanContent>({
    title: plan.title,
    objective: plan.objective,
    design_type: plan.design_type,
    hypotheses: plan.hypotheses,
    conditions: plan.conditions,
    variables: plan.variables,
    participant_plan: plan.participant_plan,
    sample_size_planning: plan.sample_size_planning,
    randomization_plan: plan.randomization_plan,
    counterbalancing_plan: plan.counterbalancing_plan,
    procedure: plan.procedure,
    analysis_plan: plan.analysis_plan,
    ethics_and_safety: plan.ethics_and_safety,
    assumptions: plan.assumptions,
    uncertainties: plan.uncertainties,
    evidence_grounded_decisions: plan.evidence_grounded_decisions,
  });
  const [note, setNote] = useState(plan.reviewer_note ?? "");
  const approvalReady = content.design_type !== "undecided"
    && Boolean(content.sample_size_planning.effect_size_metric)
    && content.sample_size_planning.expected_effect_size !== null
    && content.sample_size_planning.alpha !== null
    && content.sample_size_planning.target_power !== null;

  if (plan.status === "stale") {
    return (
      <div className="stale-plan">
        <strong>实验方案已过期</strong>
        <p>上游证据综合已经变化。旧方案保留用于审计，但不能继续批准。</p>
        <button disabled={loading} onClick={onRegenerate}>根据最新证据重新生成</button>
      </div>
    );
  }

  return (
    <section className="experiment-editor">
      <div className="evidence-item-heading">
        <div>
          <span className="section-kicker">阶段 3 · 实验设计</span>
          <h3>证据驱动实验方案</h3>
          <small>{plan.generation.model ?? (plan.generation.generator === "human" ? "人工复核版本" : "本地保守草案")}</small>
        </div>
        <span className={`evidence-status ${plan.status}`}>
          {reviewStatusLabel(plan.status as ReviewStatus)}
        </span>
      </div>

      <label>
        方案标题
        <input
          value={content.title}
          onChange={(event) => setContent((current) => ({ ...current, title: event.target.value }))}
        />
      </label>
      <label>
        研究目标
        <textarea
          rows={4}
          value={content.objective}
          onChange={(event) => setContent((current) => ({ ...current, objective: event.target.value }))}
        />
      </label>
      <label>
        实验设计类型
        <select
          value={content.design_type}
          onChange={(event) => setContent((current) => ({
            ...current,
            design_type: event.target.value as ExperimentDesignType,
          }))}
        >
          <option value="undecided">待确定</option>
          <option value="within_subjects">组内设计</option>
          <option value="between_subjects">组间设计</option>
          <option value="mixed">混合设计</option>
          <option value="quasi_experimental">准实验设计</option>
        </select>
      </label>

      <ExperimentSection title="研究假设">
        {content.hypotheses.map((hypothesis, index) => (
          <div className="experiment-card" key={`hypothesis-${index}`}>
            <strong>假设 {index + 1}</strong>
            <label>
              备择假设
              <textarea
                rows={2}
                value={hypothesis.statement}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  hypotheses: current.hypotheses.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, statement: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <label>
              零假设
              <textarea
                rows={2}
                value={hypothesis.null_hypothesis}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  hypotheses: current.hypotheses.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, null_hypothesis: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <div className="field-grid">
              <label>
                方向
                <select
                  value={hypothesis.direction}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    hypotheses: current.hypotheses.map((item, itemIndex) =>
                      itemIndex === index
                        ? { ...item, direction: event.target.value as typeof item.direction }
                        : item
                    ),
                  }))}
                >
                  <option value="non_directional">非方向性</option>
                  <option value="increase">预期增加</option>
                  <option value="decrease">预期降低</option>
                </select>
              </label>
              <label>
                主要结局
                <input
                  value={hypothesis.primary_outcome}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    hypotheses: current.hypotheses.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, primary_outcome: event.target.value } : item
                    ),
                  }))}
                />
              </label>
            </div>
            <EvidenceReferencePicker
              matrix={matrix}
              selected={hypothesis.evidence_item_ids}
              onChange={(selected) => setContent((current) => ({
                ...current,
                hypotheses: current.hypotheses.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, evidence_item_ids: selected } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      <ExperimentSection title="实验条件">
        {content.conditions.map((condition, index) => (
          <div className="experiment-card compact-card" key={`condition-${index}`}>
            <input
              value={condition.name}
              onChange={(event) => setContent((current) => ({
                ...current,
                conditions: current.conditions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, name: event.target.value } : item
                ),
              }))}
            />
            <textarea
              rows={2}
              value={condition.description}
              onChange={(event) => setContent((current) => ({
                ...current,
                conditions: current.conditions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, description: event.target.value } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      <ExperimentSection title="变量与操作化">
        {content.variables.map((variable, index) => (
          <div className="experiment-card" key={`variable-${index}`}>
            <div className="field-grid">
              <label>
                变量名称
                <input
                  value={variable.name}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    variables: current.variables.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, name: event.target.value } : item
                    ),
                  }))}
                />
              </label>
              <label>
                变量角色
                <select
                  value={variable.role}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    variables: current.variables.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, role: event.target.value as VariableRole } : item
                    ),
                  }))}
                >
                  <option value="independent">自变量</option>
                  <option value="dependent">因变量</option>
                  <option value="control">控制变量</option>
                  <option value="covariate">协变量</option>
                  <option value="manipulation_check">操纵检验</option>
                </select>
              </label>
            </div>
            {([
              ["operational_definition", "操作化定义"],
              ["measurement_method", "测量或记录方法"],
              ["measurement_timing", "测量时点"],
            ] as const).map(([field, label]) => (
              <label key={field}>
                {label}
                <textarea
                  rows={2}
                  value={variable[field]}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    variables: current.variables.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, [field]: event.target.value } : item
                    ),
                  }))}
                />
              </label>
            ))}
            <EvidenceReferencePicker
              matrix={matrix}
              selected={variable.evidence_item_ids}
              onChange={(selected) => setContent((current) => ({
                ...current,
                variables: current.variables.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, evidence_item_ids: selected } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      <ExperimentSection title="被试与招募">
        <label>
          目标人群
          <input
            value={content.participant_plan.target_population}
            onChange={(event) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, target_population: event.target.value },
            }))}
          />
        </label>
        <div className="field-grid">
          <StringListField
            label="纳入标准"
            value={content.participant_plan.inclusion_criteria}
            onChange={(value) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, inclusion_criteria: value },
            }))}
          />
          <StringListField
            label="排除标准"
            value={content.participant_plan.exclusion_criteria}
            onChange={(value) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, exclusion_criteria: value },
            }))}
          />
        </div>
        <label>
          招募策略
          <textarea
            rows={2}
            value={content.participant_plan.recruitment_strategy}
            onChange={(event) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, recruitment_strategy: event.target.value },
            }))}
          />
        </label>
        <label>
          抽样方法
          <input
            value={content.participant_plan.sampling_method}
            onChange={(event) => setContent((current) => ({
              ...current,
              participant_plan: { ...current.participant_plan, sampling_method: event.target.value },
            }))}
          />
        </label>
      </ExperimentSection>

      <ExperimentSection title="功效分析输入">
        <div className="power-warning">
          此处只记录计算输入，不会生成最终样本量。样本量将在确定性计算模块中产生。
        </div>
        <label>
          计划主要检验
          <input
            value={content.sample_size_planning.planned_primary_test}
            onChange={(event) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, planned_primary_test: event.target.value },
            }))}
          />
        </label>
        <div className="power-grid">
          <label>
            效应量指标
            <input
              value={content.sample_size_planning.effect_size_metric ?? ""}
              placeholder="例如 Cohen's dz"
              onChange={(event) => setContent((current) => ({
                ...current,
                sample_size_planning: { ...current.sample_size_planning, effect_size_metric: event.target.value || null },
              }))}
            />
          </label>
          <NumericNullableField
            label="预期效应量"
            value={content.sample_size_planning.expected_effect_size}
            onChange={(value) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, expected_effect_size: value },
            }))}
          />
          <NumericNullableField
            label="显著性水平 α"
            value={content.sample_size_planning.alpha}
            min={0.001}
            max={0.999}
            step={0.001}
            onChange={(value) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, alpha: value },
            }))}
          />
          <NumericNullableField
            label="目标检验效能"
            value={content.sample_size_planning.target_power}
            min={0.01}
            max={0.99}
            step={0.01}
            onChange={(value) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, target_power: value },
            }))}
          />
          <NumericNullableField
            label="预计脱落比例"
            value={content.sample_size_planning.attrition_allowance}
            min={0}
            max={0.99}
            step={0.01}
            onChange={(value) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, attrition_allowance: value },
            }))}
          />
        </div>
        <label>
          效应量依据
          <textarea
            rows={2}
            value={content.sample_size_planning.effect_size_basis}
            onChange={(event) => setContent((current) => ({
              ...current,
              sample_size_planning: { ...current.sample_size_planning, effect_size_basis: event.target.value },
            }))}
          />
        </label>
        <small>{content.sample_size_planning.calculation_note}</small>
      </ExperimentSection>

      <ExperimentSection title="随机化与顺序控制">
        <label>
          随机化计划
          <textarea
            rows={3}
            value={content.randomization_plan}
            onChange={(event) => setContent((current) => ({ ...current, randomization_plan: event.target.value }))}
          />
        </label>
        <label>
          顺序平衡计划
          <textarea
            rows={3}
            value={content.counterbalancing_plan}
            onChange={(event) => setContent((current) => ({ ...current, counterbalancing_plan: event.target.value }))}
          />
        </label>
      </ExperimentSection>

      <ExperimentSection title="实验流程">
        {content.procedure.map((step, index) => (
          <div className="experiment-card procedure-card" key={`procedure-${step.order}`}>
            <span className="procedure-order">{step.order}</span>
            <label>
              步骤名称
              <input
                value={step.name}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  procedure: current.procedure.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, name: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <label>
              说明
              <textarea
                rows={2}
                value={step.description}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  procedure: current.procedure.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, description: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <NumericNullableField
              label="预计分钟数"
              value={step.duration_minutes}
              min={1}
              step={1}
              onChange={(value) => setContent((current) => ({
                ...current,
                procedure: current.procedure.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, duration_minutes: value } : item
                ),
              }))}
            />
            <StringListField
              label="采集数据"
              value={step.data_collected}
              onChange={(value) => setContent((current) => ({
                ...current,
                procedure: current.procedure.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, data_collected: value } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      <ExperimentSection title="统计分析计划">
        {content.analysis_plan.map((analysis, index) => (
          <div className="experiment-card" key={`analysis-${index}`}>
            <strong>对应假设 {analysis.hypothesis_index}</strong>
            <label>
              方法
              <textarea
                rows={2}
                value={analysis.method}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, method: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <label>
              结局
              <input
                value={analysis.outcome}
                onChange={(event) => setContent((current) => ({
                  ...current,
                  analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, outcome: event.target.value } : item
                  ),
                }))}
              />
            </label>
            <StringListField
              label="预测变量"
              value={analysis.predictors}
              onChange={(value) => setContent((current) => ({
                ...current,
                analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, predictors: value } : item
                ),
              }))}
            />
            <StringListField
              label="需要检查的假设"
              value={analysis.assumptions_to_check}
              onChange={(value) => setContent((current) => ({
                ...current,
                analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, assumptions_to_check: value } : item
                ),
              }))}
            />
            {([
              ["missing_data_strategy", "缺失数据策略"],
              ["multiplicity_strategy", "多重比较策略"],
            ] as const).map(([field, label]) => (
              <label key={field}>
                {label}
                <textarea
                  rows={2}
                  value={analysis[field]}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    analysis_plan: current.analysis_plan.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, [field]: event.target.value } : item
                    ),
                  }))}
                />
              </label>
            ))}
          </div>
        ))}
      </ExperimentSection>

      <div className="field-grid">
        <StringListField
          label="伦理与安全"
          value={content.ethics_and_safety}
          onChange={(value) => setContent((current) => ({ ...current, ethics_and_safety: value }))}
        />
        <StringListField
          label="当前假设"
          value={content.assumptions}
          onChange={(value) => setContent((current) => ({ ...current, assumptions: value }))}
        />
      </div>
      <StringListField
        label="尚待确认的不确定性"
        value={content.uncertainties}
        onChange={(value) => setContent((current) => ({ ...current, uncertainties: value }))}
      />

      <ExperimentSection title="证据支持的设计决策">
        {content.evidence_grounded_decisions.map((decision, index) => (
          <div className="experiment-card" key={`decision-${index}`}>
            <textarea
              rows={2}
              value={decision.decision}
              onChange={(event) => setContent((current) => ({
                ...current,
                evidence_grounded_decisions: current.evidence_grounded_decisions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, decision: event.target.value } : item
                ),
              }))}
            />
            <textarea
              rows={2}
              value={decision.rationale}
              onChange={(event) => setContent((current) => ({
                ...current,
                evidence_grounded_decisions: current.evidence_grounded_decisions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, rationale: event.target.value } : item
                ),
              }))}
            />
            <EvidenceReferencePicker
              matrix={matrix}
              selected={decision.evidence_item_ids}
              onChange={(selected) => setContent((current) => ({
                ...current,
                evidence_grounded_decisions: current.evidence_grounded_decisions.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, evidence_item_ids: selected } : item
                ),
              }))}
            />
          </div>
        ))}
      </ExperimentSection>

      {!approvalReady && (
        <div className="approval-readiness">
          批准前必须确定设计类型，并填写效应量指标、预期效应量、α 和目标检验效能。
        </div>
      )}
      <label>
        实验方案复核备注
        <textarea rows={3} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="evidence-review-actions">
        <button
          title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3}
          onClick={() => onReview(content, "needs_revision", note)}
        >
          标记需修订
        </button>
        <button
          className="approve-evidence"
          disabled={loading || !approvalReady}
          onClick={() => onReview(content, "approved", note)}
        >
          批准实验方案
        </button>
      </div>
    </section>
  );
}

function ExperimentSection({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="experiment-section">
      <h4>{title}</h4>
      {children}
    </div>
  );
}

function EvidenceReferencePicker({
  matrix,
  selected,
  onChange,
}: {
  matrix: EvidenceMatrixRow[];
  selected: string[];
  onChange: (selected: string[]) => void;
}) {
  return (
    <div className="evidence-reference-picker">
      <span>证据引用</span>
      {matrix.map((row) => {
        const checked = selected.includes(row.evidence_item_id);
        return (
          <label key={row.evidence_item_id}>
            <input
              type="checkbox"
              checked={checked}
              onChange={() => onChange(
                checked
                  ? selected.filter((id) => id !== row.evidence_item_id)
                  : [...selected, row.evidence_item_id],
              )}
            />
            {row.citation}
          </label>
        );
      })}
    </div>
  );
}

function StringListField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string[];
  onChange: (value: string[]) => void;
}) {
  return (
    <label>
      {label} <small>每行一项</small>
      <textarea
        rows={4}
        value={value.join("\n")}
        onChange={(event) => onChange(
          event.target.value.split("\n").map((item) => item.trim()).filter(Boolean),
        )}
      />
    </label>
  );
}

function NumericNullableField({
  label,
  value,
  onChange,
  min,
  max,
  step,
}: {
  label: string;
  value: number | null;
  onChange: (value: number | null) => void;
  min?: number;
  max?: number;
  step?: number;
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        value={value ?? ""}
        min={min}
        max={max}
        step={step}
        onChange={(event) => onChange(event.target.value ? Number(event.target.value) : null)}
      />
    </label>
  );
}

function StudyPreparationPanel({
  experimentPlan,
  preparation,
  loading,
  onCalculatePower,
  onReviewPower,
  onGenerateContract,
  onReviewContract,
  onDownloadTemplate,
}: {
  experimentPlan: ExperimentPlan;
  preparation: StudyPreparation | null;
  loading: boolean;
  onCalculatePower: (request: PowerAnalysisRequest) => void;
  onReviewPower: (status: "approved" | "needs_revision", note: string) => void;
  onGenerateContract: () => void;
  onReviewContract: (
    content: DataContractContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onDownloadTemplate: () => void;
}) {
  const defaultTest: PowerTestType = experimentPlan.design_type === "within_subjects"
    ? "paired_t"
    : "independent_t";
  const [request, setRequest] = useState<PowerAnalysisRequest>({
    test_type: preparation?.power_analysis?.request.test_type ?? defaultTest,
    effect_size: preparation?.power_analysis?.request.effect_size
      ?? experimentPlan.sample_size_planning.expected_effect_size
      ?? 0.5,
    alpha: preparation?.power_analysis?.request.alpha
      ?? experimentPlan.sample_size_planning.alpha
      ?? 0.05,
    target_power: preparation?.power_analysis?.request.target_power
      ?? experimentPlan.sample_size_planning.target_power
      ?? 0.8,
    alternative: preparation?.power_analysis?.request.alternative ?? "two-sided",
    groups: preparation?.power_analysis?.request.groups
      ?? Math.max(2, experimentPlan.conditions.length),
    allocation_ratio: preparation?.power_analysis?.request.allocation_ratio ?? 1,
    attrition_rate: preparation?.power_analysis?.request.attrition_rate
      ?? experimentPlan.sample_size_planning.attrition_allowance
      ?? 0,
    sensitivity_effect_sizes: preparation?.power_analysis?.request.sensitivity_effect_sizes
      ?? [0.3, 0.5, 0.7],
    sensitivity_powers: preparation?.power_analysis?.request.sensitivity_powers
      ?? [0.8, 0.9],
  });
  const [powerNote, setPowerNote] = useState(
    preparation?.power_analysis?.reviewer_note ?? "",
  );

  return (
    <section className="preparation-panel">
      <div className="evidence-item-heading">
        <div>
          <span className="section-kicker">研究执行准备</span>
          <h3>确定性功效分析与数据契约</h3>
        </div>
      </div>

      <div className="preparation-section">
        <h4>功效分析参数</h4>
        <div className="power-grid">
          <label>
            统计检验
            <select
              value={request.test_type}
              onChange={(event) => setRequest((current) => ({
                ...current,
                test_type: event.target.value as PowerTestType,
                groups: event.target.value === "one_way_anova" ? Math.max(3, current.groups) : 2,
                allocation_ratio: 1,
                alternative: event.target.value === "one_way_anova" ? "two-sided" : current.alternative,
              }))}
            >
              <option value="independent_t">独立样本 t 检验</option>
              <option value="paired_t">配对样本 t 检验</option>
              <option value="one_way_anova">平衡单因素 ANOVA</option>
              <option value="correlation">相关分析（Fisher z 近似）</option>
            </select>
          </label>
          <label>
            效应量
            <input
              type="number"
              min={0.001}
              max={request.test_type === "correlation" ? 0.999 : undefined}
              step={0.01}
              value={request.effect_size}
              onChange={(event) => setRequest((current) => ({
                ...current,
                effect_size: Number(event.target.value),
              }))}
            />
          </label>
          <label>
            α
            <input
              type="number"
              min={0.001}
              max={0.999}
              step={0.001}
              value={request.alpha}
              onChange={(event) => setRequest((current) => ({ ...current, alpha: Number(event.target.value) }))}
            />
          </label>
          <label>
            目标效能
            <input
              type="number"
              min={0.01}
              max={0.99}
              step={0.01}
              value={request.target_power}
              onChange={(event) => setRequest((current) => ({ ...current, target_power: Number(event.target.value) }))}
            />
          </label>
          <label>
            检验方向
            <select
              value={request.alternative}
              disabled={request.test_type === "one_way_anova"}
              onChange={(event) => setRequest((current) => ({
                ...current,
                alternative: event.target.value as PowerAnalysisRequest["alternative"],
              }))}
            >
              <option value="two-sided">双侧</option>
              <option value="larger">单侧：较大</option>
              <option value="smaller">单侧：较小</option>
            </select>
          </label>
          <label>
            组数
            <input
              type="number"
              min={2}
              max={12}
              disabled={request.test_type !== "one_way_anova"}
              value={request.groups}
              onChange={(event) => setRequest((current) => ({ ...current, groups: Number(event.target.value) }))}
            />
          </label>
          <label>
            组间分配比
            <input
              type="number"
              min={0.1}
              max={10}
              step={0.1}
              disabled={request.test_type !== "independent_t"}
              value={request.allocation_ratio}
              onChange={(event) => setRequest((current) => ({ ...current, allocation_ratio: Number(event.target.value) }))}
            />
          </label>
          <label>
            预计脱落率
            <input
              type="number"
              min={0}
              max={0.99}
              step={0.01}
              value={request.attrition_rate}
              onChange={(event) => setRequest((current) => ({ ...current, attrition_rate: Number(event.target.value) }))}
            />
          </label>
        </div>
        <div className="field-grid">
          <NumberListField
            label="敏感性效应量"
            value={request.sensitivity_effect_sizes}
            onChange={(value) => setRequest((current) => ({ ...current, sensitivity_effect_sizes: value }))}
          />
          <NumberListField
            label="敏感性目标效能"
            value={request.sensitivity_powers}
            onChange={(value) => setRequest((current) => ({ ...current, sensitivity_powers: value }))}
          />
        </div>
        <button
          className="primary-button compact"
          disabled={loading || request.effect_size <= 0}
          onClick={() => onCalculatePower(request)}
        >
          {preparation?.power_analysis ? "重新计算" : "计算所需样本量"}
        </button>
      </div>

      {preparation?.power_analysis && (
        <PowerAnalysisResult
          analysis={preparation.power_analysis}
          loading={loading}
          note={powerNote}
          onNote={setPowerNote}
          onReview={onReviewPower}
        />
      )}

      <div className="preparation-section">
        <div className="section-action-heading">
          <div>
            <h4>数据契约</h4>
            <p>定义每列的数据类型、编码、范围、敏感性和采集来源。</p>
          </div>
          {!preparation?.data_contract && (
            <button disabled={loading} onClick={onGenerateContract}>生成数据字典</button>
          )}
        </div>
        {preparation?.data_contract && (
          <DataContractEditor
            contract={preparation.data_contract}
            loading={loading}
            onReview={onReviewContract}
            onDownload={onDownloadTemplate}
          />
        )}
      </div>
    </section>
  );
}

function PowerAnalysisResult({
  analysis,
  loading,
  note,
  onNote,
  onReview,
}: {
  analysis: PowerAnalysis;
  loading: boolean;
  note: string;
  onNote: (value: string) => void;
  onReview: (status: "approved" | "needs_revision", note: string) => void;
}) {
  const primary = analysis.primary_result;
  return (
    <div className="preparation-section power-results">
      <div className="evidence-item-heading">
        <div>
          <h4>功效分析结果</h4>
          <small>{analysis.method}</small>
        </div>
        <span className={`evidence-status ${analysis.status}`}>
          {preparationStatusLabel(analysis.status)}
        </span>
      </div>
      {analysis.status === "stale" && <div className="approval-readiness">实验方案已变化，请重新计算。</div>}
      <div className="power-result-summary">
        <div><span>原始总样本量</span><strong>{primary.nominal_total_n}</strong></div>
        <div><span>脱落调整后</span><strong>{primary.adjusted_total_n}</strong></div>
        <div><span>原始分组</span><strong>{primary.nominal_per_group.join(" / ")}</strong></div>
        <div><span>调整后分组</span><strong>{primary.adjusted_per_group.join(" / ")}</strong></div>
      </div>
      <div className="matrix-scroll">
        <table className="sensitivity-table">
          <thead><tr><th>效应量</th><th>目标效能</th><th>原始 N</th><th>调整后 N</th><th>调整后分组</th></tr></thead>
          <tbody>
            {[primary, ...analysis.sensitivity_results].map((scenario, index) => (
              <tr key={`${scenario.effect_size}-${scenario.target_power}-${index}`}>
                <td>{scenario.effect_size.toFixed(3)}</td>
                <td>{scenario.target_power.toFixed(2)}</td>
                <td>{scenario.nominal_total_n}</td>
                <td>{scenario.adjusted_total_n}</td>
                <td>{scenario.adjusted_per_group.join(" / ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="package-versions">
        {Object.entries(analysis.package_versions).map(([name, version]) => (
          <span key={name}>{name} {version}</span>
        ))}
      </div>
      <label>
        复核备注
        <textarea rows={2} value={note} onChange={(event) => onNote(event.target.value)} />
      </label>
      <div className="evidence-review-actions">
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3} onClick={() => onReview("needs_revision", note)}>
          标记需修订
        </button>
        <button className="approve-evidence" disabled={loading || analysis.status === "stale"} onClick={() => onReview("approved", note)}>
          批准功效分析
        </button>
      </div>
    </div>
  );
}

function DataContractEditor({
  contract,
  loading,
  onReview,
  onDownload,
}: {
  contract: DataContract;
  loading: boolean;
  onReview: (
    content: DataContractContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onDownload: () => void;
}) {
  const [content, setContent] = useState<DataContractContent>({
    row_grain: contract.row_grain,
    primary_key_fields: contract.primary_key_fields,
    fields: contract.fields,
    collection_notes: contract.collection_notes,
  });
  const [note, setNote] = useState(contract.reviewer_note ?? "");
  return (
    <div className="data-contract-editor">
      <div className="evidence-item-heading">
        <span className={`evidence-status ${contract.status}`}>
          {preparationStatusLabel(contract.status)}
        </span>
      </div>
      {contract.status === "stale" && <div className="approval-readiness">实验方案已变化，请重新生成数据契约。</div>}
      <label>
        每行数据代表什么
        <textarea
          rows={2}
          value={content.row_grain}
          onChange={(event) => setContent((current) => ({ ...current, row_grain: event.target.value }))}
        />
      </label>
      <StringListField
        label="联合主键字段"
        value={content.primary_key_fields}
        onChange={(value) => setContent((current) => ({ ...current, primary_key_fields: value }))}
      />
      <div className="data-field-list">
        {content.fields.map((field, index) => (
          <div className="data-field-card" key={`${field.key}-${index}`}>
            <div className="field-grid">
              <label>
                字段名
                <input
                  value={field.key}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, key: event.target.value } : item),
                  }))}
                />
              </label>
              <label>
                中文标签
                <input
                  value={field.label}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, label: event.target.value } : item),
                  }))}
                />
              </label>
            </div>
            <div className="field-grid">
              <label>
                数据类型
                <select
                  value={field.data_type}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, data_type: event.target.value as DataField["data_type"] } : item),
                  }))}
                >
                  <option value="string">文本</option>
                  <option value="integer">整数</option>
                  <option value="float">数值</option>
                  <option value="category">分类</option>
                  <option value="boolean">布尔</option>
                  <option value="datetime">日期时间</option>
                </select>
              </label>
              <label>
                单位
                <input
                  value={field.unit ?? ""}
                  onChange={(event) => setContent((current) => ({
                    ...current,
                    fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, unit: event.target.value || null } : item),
                  }))}
                />
              </label>
            </div>
            <div className="field-flags">
              <label><input type="checkbox" checked={field.required} onChange={(event) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, required: event.target.checked } : item) }))} />必填</label>
              <label><input type="checkbox" checked={field.sensitive} onChange={(event) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, sensitive: event.target.checked } : item) }))} />敏感字段</label>
            </div>
            <div className="field-grid">
              <StringListField
                label="分类编码"
                value={field.categories}
                onChange={(value) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, categories: value } : item) }))}
              />
              <StringListField
                label="缺失值编码"
                value={field.missing_values}
                onChange={(value) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, missing_values: value } : item) }))}
              />
            </div>
            <label>
              测量时点
              <input value={field.measurement_timing} onChange={(event) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, measurement_timing: event.target.value } : item) }))} />
            </label>
            <label>
              数据来源
              <textarea rows={2} value={field.source} onChange={(event) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, source: event.target.value } : item) }))} />
            </label>
            <StringListField
              label="校验规则"
              value={field.validation_rules}
              onChange={(value) => setContent((current) => ({ ...current, fields: current.fields.map((item, itemIndex) => itemIndex === index ? { ...item, validation_rules: value } : item) }))}
            />
          </div>
        ))}
      </div>
      <StringListField
        label="采集说明"
        value={content.collection_notes}
        onChange={(value) => setContent((current) => ({ ...current, collection_notes: value }))}
      />
      <label>
        复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="evidence-review-actions contract-actions">
        {contract.status === "approved" && (
          <button className="download-template" disabled={loading} onClick={onDownload}>下载 CSV 模板</button>
        )}
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3} onClick={() => onReview(content, "needs_revision", note)}>标记需修订</button>
        <button className="approve-evidence" disabled={loading || contract.status === "stale"} onClick={() => onReview(content, "approved", note)}>批准数据契约</button>
      </div>
    </div>
  );
}

function NumberListField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number[];
  onChange: (value: number[]) => void;
}) {
  return (
    <label>
      {label} <small>逗号分隔</small>
      <input
        value={value.join(", ")}
        onChange={(event) => onChange(
          event.target.value.split(",").map((item) => Number(item.trim())).filter((item) => Number.isFinite(item) && item > 0),
        )}
      />
    </label>
  );
}

function preparationStatusLabel(status: PreparationStatus) {
  return {
    pending_review: "待复核",
    approved: "已批准",
    needs_revision: "需修订",
    stale: "已过期",
  }[status];
}

function DatasetPanel({
  registry,
  loading,
  onUpload,
  onReview,
  onDownload,
}: {
  registry: DatasetRegistry | null;
  loading: boolean;
  onUpload: (file: File) => void;
  onReview: (
    datasetId: string,
    status: "analysis_ready" | "needs_revision",
    note: string,
  ) => void;
  onDownload: (dataset: DatasetVersion) => void;
}) {
  const datasets = [...(registry?.datasets ?? [])].reverse();
  return (
    <section className="dataset-panel">
      <div className="section-action-heading">
        <div>
          <span className="section-kicker">数据接入与质量控制</span>
          <h3>不可变数据集版本</h3>
          <p>每次上传都会保留原始文件并产生独立版本，校验不会修改数据。</p>
        </div>
        <label className={`dataset-upload ${loading ? "disabled" : ""}`}>
          上传 CSV
          <input
            type="file"
            accept=".csv,text/csv"
            disabled={loading}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) onUpload(file);
              event.target.value = "";
            }}
          />
        </label>
      </div>
      {!datasets.length && (
        <div className="dataset-empty">
          <strong>尚未上传数据</strong>
          <p>先下载数据模板并完成采集，再上传 UTF-8 CSV 进行确定性校验。</p>
        </div>
      )}
      <div className="dataset-list">
        {datasets.map((dataset) => (
          <DatasetVersionCard
            key={dataset.id}
            dataset={dataset}
            active={registry?.active_dataset_id === dataset.id}
            loading={loading}
            onReview={onReview}
            onDownload={onDownload}
          />
        ))}
      </div>
    </section>
  );
}

function DatasetVersionCard({
  dataset,
  active,
  loading,
  onReview,
  onDownload,
}: {
  dataset: DatasetVersion;
  active: boolean;
  loading: boolean;
  onReview: (
    datasetId: string,
    status: "analysis_ready" | "needs_revision",
    note: string,
  ) => void;
  onDownload: (dataset: DatasetVersion) => void;
}) {
  const [note, setNote] = useState(dataset.reviewer_note ?? "");
  const report = dataset.quality_report;
  return (
    <article className={`dataset-version ${active ? "active" : ""}`}>
      <div className="dataset-version-heading">
        <div>
          <div className="dataset-version-title">
            <strong>版本 {dataset.version} · {dataset.filename}</strong>
            {active && <span className="active-dataset">当前分析版本</span>}
          </div>
          <small>
            {(dataset.byte_size / 1024).toFixed(1)} KB · SHA-256 {dataset.sha256.slice(0, 12)}… · {report.validator_version}
          </small>
        </div>
        <span className={`dataset-status ${dataset.status}`}>
          {datasetStatusLabel(dataset.status)}
        </span>
      </div>
      {dataset.status === "stale" && (
        <div className="approval-readiness">数据契约已变化；该版本仍可追溯，但不能进入新的统计分析。</div>
      )}
      <div className="quality-summary">
        <div><span>数据行</span><strong>{report.row_count}</strong></div>
        <div><span>字段</span><strong>{report.column_count}</strong></div>
        <div className={report.error_count ? "quality-error" : ""}><span>错误</span><strong>{report.error_count}</strong></div>
        <div className={report.warning_count ? "quality-warning" : ""}><span>警告</span><strong>{report.warning_count}</strong></div>
      </div>
      <div className="quality-issues">
        <h4>质量问题</h4>
        {!report.issues.length && <p className="quality-clear">未发现契约或数据错误。</p>}
        {report.issues.map((issue) => (
          <div className={`quality-issue ${issue.severity}`} key={`${issue.code}-${issue.field_key ?? "all"}-${issue.message}`}>
            <span>{issue.severity === "error" ? "错误" : "警告"}</span>
            <div>
              <strong>{issue.field_key ? `${issue.field_key}：` : ""}{issue.message}</strong>
              <small>
                {issue.occurrence_count} 处
                {issue.row_numbers.length ? ` · CSV 行 ${issue.row_numbers.join(", ")}` : ""}
              </small>
            </div>
          </div>
        ))}
      </div>
      <div className="matrix-scroll">
        <table className="quality-table">
          <thead>
            <tr><th>字段</th><th>缺失数</th><th>缺失率</th><th>无效值</th><th>不同值</th></tr>
          </thead>
          <tbody>
            {report.field_summaries.map((field) => (
              <tr key={field.field_key}>
                <td>{field.field_key}</td>
                <td>{field.missing_count}</td>
                <td>{(field.missing_rate * 100).toFixed(1)}%</td>
                <td>{field.invalid_count}</td>
                <td>{field.distinct_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <label>
        数据复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="dataset-actions">
        <button onClick={() => onDownload(dataset)} disabled={loading}>下载原始数据</button>
        <button
          title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3 || dataset.status === "stale"}
          onClick={() => onReview(dataset.id, "needs_revision", note)}
        >
          标记需修订
        </button>
        <button
          className="approve-dataset"
          disabled={loading || !report.valid_for_analysis || dataset.status === "stale"}
          onClick={() => onReview(dataset.id, "analysis_ready", note)}
        >
          批准进入分析
        </button>
      </div>
    </article>
  );
}

function datasetStatusLabel(status: DatasetStatus) {
  return {
    validation_failed: "校验未通过",
    pending_review: "待人工复核",
    analysis_ready: "分析就绪",
    needs_revision: "需修订",
    stale: "已过期",
  }[status];
}

function AnalysisPanel({
  workspace,
  contract,
  loading,
  onGenerate,
  onReviewPlan,
  onExecute,
  onReviewResult,
}: {
  workspace: AnalysisWorkspace | null;
  contract: DataContract;
  loading: boolean;
  onGenerate: () => void;
  onReviewPlan: (
    content: AnalysisPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onExecute: () => void;
  onReviewResult: (status: "approved" | "needs_revision", note: string) => void;
}) {
  return (
    <section className="analysis-panel">
      <div className="section-action-heading">
        <div>
          <span className="section-kicker">确定性统计执行</span>
          <h3>分析计划与统计结果</h3>
          <p>统计数值由版本化代码计算；计划和结果分别需要人工复核。</p>
        </div>
        {(!workspace?.plan
          || workspace.plan.status === "stale"
          || workspace.plan.status === "needs_revision") && (
          <button disabled={loading} onClick={onGenerate}>
            {workspace?.plan ? "重新生成分析计划" : "生成分析计划"}
          </button>
        )}
      </div>
      {!workspace?.plan && (
        <div className="dataset-empty">
          <strong>分析就绪数据集已锁定</strong>
          <p>下一步将把实验假设、功效分析参数和数据字段映射为可执行计划。</p>
        </div>
      )}
      {workspace?.plan && (
        <AnalysisPlanEditor
          key={workspace.plan.id}
          plan={workspace.plan}
          contract={contract}
          loading={loading}
          onReview={onReviewPlan}
          onExecute={onExecute}
        />
      )}
      {workspace?.result && (
        <AnalysisResultPanel
          result={workspace.result}
          loading={loading}
          onReview={onReviewResult}
        />
      )}
    </section>
  );
}

function AnalysisPlanEditor({
  plan,
  contract,
  loading,
  onReview,
  onExecute,
}: {
  plan: StatisticalAnalysisPlan;
  contract: DataContract;
  loading: boolean;
  onReview: (
    content: AnalysisPlanContent,
    status: "approved" | "needs_revision",
    note: string,
  ) => void;
  onExecute: () => void;
}) {
  const [content, setContent] = useState<AnalysisPlanContent>({
    test_type: plan.test_type,
    outcome_field: plan.outcome_field,
    group_field: plan.group_field,
    subject_field: plan.subject_field,
    predictor_field: plan.predictor_field,
    group_values: plan.group_values,
    alpha: plan.alpha,
    alternative: plan.alternative,
    aggregation: plan.aggregation,
    rationale: plan.rationale,
    assumptions_to_check: plan.assumptions_to_check,
    missing_data_strategy: plan.missing_data_strategy,
    multiplicity_strategy: plan.multiplicity_strategy,
  });
  const [note, setNote] = useState(plan.reviewer_note ?? "");
  const numericFields = contract.fields.filter((field) => ["integer", "float"].includes(field.data_type));
  const categoryFields = contract.fields.filter((field) => field.data_type === "category");
  const isCorrelation = content.test_type === "pearson_correlation";
  return (
    <div className="analysis-plan-card">
      <div className="dataset-version-heading">
        <div>
          <h4>统计分析计划</h4>
          <small>执行前请核对分析单位、字段映射、检验方向和缺失数据策略。</small>
        </div>
        <span className={`analysis-status ${plan.status}`}>{analysisStatusLabel(plan.status)}</span>
      </div>
      {plan.status === "stale" && <div className="approval-readiness">实验、契约或活动数据集已变化，请重新生成计划。</div>}
      <div className="power-grid">
        <label>
          统计检验
          <select
            value={content.test_type}
            onChange={(event) => {
              const testType = event.target.value as AnalysisTestType;
              const correlation = testType === "pearson_correlation";
              setContent((current) => ({
                ...current,
                test_type: testType,
                group_field: correlation ? null : current.group_field ?? categoryFields[0]?.key ?? null,
                group_values: correlation ? [] : current.group_values,
                predictor_field: correlation ? current.predictor_field ?? numericFields.find((field) => field.key !== current.outcome_field)?.key ?? null : null,
                aggregation: correlation ? "subject_mean" : "subject_condition_mean",
                alternative: testType === "one_way_anova" ? "two-sided" : current.alternative,
              }));
            }}
          >
            <option value="welch_t">Welch 独立样本 t</option>
            <option value="paired_t">配对样本 t</option>
            <option value="one_way_anova">单因素 ANOVA</option>
            <option value="pearson_correlation">Pearson 相关</option>
          </select>
        </label>
        <label>
          结局字段
          <select value={content.outcome_field} onChange={(event) => setContent((current) => ({ ...current, outcome_field: event.target.value }))}>
            {numericFields.map((field) => <option value={field.key} key={field.key}>{field.key} · {field.label}</option>)}
          </select>
        </label>
        <label>
          参与者字段
          <select value={content.subject_field} onChange={(event) => setContent((current) => ({ ...current, subject_field: event.target.value }))}>
            {contract.fields.map((field) => <option value={field.key} key={field.key}>{field.key} · {field.label}</option>)}
          </select>
        </label>
        {!isCorrelation && (
          <label>
            分组字段
            <select value={content.group_field ?? ""} onChange={(event) => setContent((current) => ({ ...current, group_field: event.target.value }))}>
              {categoryFields.map((field) => <option value={field.key} key={field.key}>{field.key} · {field.label}</option>)}
            </select>
          </label>
        )}
        {isCorrelation && (
          <label>
            预测字段
            <select value={content.predictor_field ?? ""} onChange={(event) => setContent((current) => ({ ...current, predictor_field: event.target.value }))}>
              {numericFields.filter((field) => field.key !== content.outcome_field).map((field) => <option value={field.key} key={field.key}>{field.key} · {field.label}</option>)}
            </select>
          </label>
        )}
        <label>
          α
          <input type="number" min={0.001} max={0.2} step={0.001} value={content.alpha} onChange={(event) => setContent((current) => ({ ...current, alpha: Number(event.target.value) }))} />
        </label>
        <label>
          检验方向
          <select disabled={content.test_type === "one_way_anova"} value={content.alternative} onChange={(event) => setContent((current) => ({ ...current, alternative: event.target.value as AnalysisPlanContent["alternative"] }))}>
            <option value="two-sided">双侧</option>
            <option value="less">较小</option>
            <option value="greater">较大</option>
          </select>
        </label>
      </div>
      {!isCorrelation && (
        <StringListField label="纳入组别" value={content.group_values} onChange={(value) => setContent((current) => ({ ...current, group_values: value }))} />
      )}
      <label>
        分析单位与聚合
        <select value={content.aggregation} onChange={(event) => setContent((current) => ({ ...current, aggregation: event.target.value as AnalysisPlanContent["aggregation"] }))}>
          <option value="subject_condition_mean">按参与者 × 条件聚合均值</option>
          <option value="subject_mean">按参与者聚合均值</option>
        </select>
      </label>
      <label>
        选择依据
        <textarea rows={3} value={content.rationale} onChange={(event) => setContent((current) => ({ ...current, rationale: event.target.value }))} />
      </label>
      <StringListField label="需检查的假设" value={content.assumptions_to_check} onChange={(value) => setContent((current) => ({ ...current, assumptions_to_check: value }))} />
      <div className="field-grid">
        <label>
          缺失数据策略
          <select value={content.missing_data_strategy} onChange={(event) => setContent((current) => ({ ...current, missing_data_strategy: event.target.value as AnalysisPlanContent["missing_data_strategy"] }))}>
            <option value="complete_case">完整案例分析</option>
          </select>
        </label>
        <label>
          多重比较策略
          <textarea rows={2} value={content.multiplicity_strategy} onChange={(event) => setContent((current) => ({ ...current, multiplicity_strategy: event.target.value }))} />
        </label>
      </div>
      <label>
        计划复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="analysis-actions">
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3 || plan.status === "stale"} onClick={() => onReview(content, "needs_revision", note)}>标记需修订</button>
        <button className="approve-analysis" disabled={loading || plan.status === "stale"} onClick={() => onReview(content, "approved", note)}>批准分析计划</button>
        {plan.status === "approved" && <button className="run-analysis" disabled={loading} onClick={onExecute}>运行确定性分析</button>}
      </div>
    </div>
  );
}

function AnalysisResultPanel({
  result,
  loading,
  onReview,
}: {
  result: AnalysisResult;
  loading: boolean;
  onReview: (status: "approved" | "needs_revision", note: string) => void;
}) {
  const [note, setNote] = useState(result.reviewer_note ?? "");
  const test = result.test_result;
  return (
    <div className="analysis-result-card">
      <div className="dataset-version-heading">
        <div>
          <h4>统计结果</h4>
          <small>{result.analysis_code_version} · {Object.entries(result.package_versions).map(([name, version]) => `${name} ${version}`).join(" · ")}</small>
        </div>
        <span className={`analysis-status ${result.status}`}>{analysisStatusLabel(result.status)}</span>
      </div>
      {result.status === "stale" && <div className="approval-readiness">分析来源已经变化，请使用新计划重新运行。</div>}
      <div className="analysis-headline">
        <div><span>检验</span><strong>{test.test_name}</strong></div>
        <div><span>{test.statistic_name}</span><strong>{formatStatistic(test.statistic)}</strong></div>
        <div><span>p 值</span><strong>{formatPValue(test.p_value)}</strong></div>
        <div><span>{test.effect_size_name}</span><strong>{formatStatistic(test.effect_size)}</strong></div>
      </div>
      <p className={`analysis-conclusion ${test.significant ? "significant" : ""}`}>{test.conclusion}</p>
      <div className="matrix-scroll">
        <table className="quality-table">
          <thead><tr><th>组别/变量</th><th>N</th><th>均值</th><th>标准差</th><th>中位数</th><th>范围</th></tr></thead>
          <tbody>
            {result.descriptives.map((item) => (
              <tr key={item.group}>
                <td>{item.group}</td><td>{item.n}</td><td>{formatStatistic(item.mean)}</td>
                <td>{item.standard_deviation === null ? "—" : formatStatistic(item.standard_deviation)}</td>
                <td>{formatStatistic(item.median)}</td><td>{formatStatistic(item.minimum)} – {formatStatistic(item.maximum)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="diagnostic-list">
        <h4>假设与数据诊断</h4>
        {result.diagnostics.map((diagnostic) => (
          <div className={`diagnostic ${diagnostic.passed === false ? "concern" : diagnostic.passed === true ? "passed" : "unknown"}`} key={diagnostic.name}>
            <strong>{diagnostic.name}</strong>
            <span>{diagnostic.interpretation}</span>
            <small>
              {diagnostic.statistic === null ? "" : `统计量 ${formatStatistic(diagnostic.statistic)}`}
              {diagnostic.p_value === null ? "" : ` · p=${formatPValue(diagnostic.p_value)}`}
            </small>
          </div>
        ))}
      </div>
      <div className="analysis-provenance">
        读取 {result.rows_read} 行，分析 {result.observations_analyzed} 个参与者级观测；
        {test.confidence_interval ? ` ${Math.round((test.confidence_level ?? 0.95) * 100)}% CI ${test.confidence_interval.map(formatStatistic).join(" 至 ")}` : " 当前检验不提供区间估计"}。
      </div>
      <label>
        结果复核备注
        <textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="analysis-actions">
        <button title={note.trim().length < 3 ? "请先填写至少 3 个字符的说明" : undefined} disabled={loading || note.trim().length < 3 || result.status === "stale"} onClick={() => onReview("needs_revision", note)}>标记需修订</button>
        <button className="approve-analysis" disabled={loading || result.status === "stale"} onClick={() => onReview("approved", note)}>批准统计结果</button>
      </div>
    </div>
  );
}

function analysisStatusLabel(status: AnalysisStatus) {
  return {
    pending_review: "待复核",
    approved: "已批准",
    needs_revision: "需修订",
    stale: "已过期",
  }[status];
}

function formatStatistic(value: number) {
  return Math.abs(value) >= 1000 || (Math.abs(value) > 0 && Math.abs(value) < 0.001)
    ? value.toExponential(3)
    : value.toFixed(3);
}

function formatPValue(value: number) {
  return value < 0.0001 ? value.toExponential(2) : value.toFixed(4);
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

function ConfidenceSelect({ value, onChange }: { value: RecommendationConfidence; onChange: (value: RecommendationConfidence) => void }) {
  return (
    <select aria-label="置信度" value={value} onChange={(event) => onChange(event.target.value as RecommendationConfidence)}>
      <option value="high">高</option><option value="moderate">中等</option><option value="low">低</option><option value="unclear">不明确</option>
    </select>
  );
}

function recommendationStatusLabel(status: RecommendationStatus) {
  return { pending_review: "待复核", approved: "已批准", needs_revision: "需修订", stale: "已过期" }[status];
}

function recommendationPriorityLabel(priority: HumanFactorsRecommendation["priority"]) {
  return { critical: "关键", high: "高", medium: "中", low: "低" }[priority];
}

function ArtifactList({
  title,
  items,
  accent = false,
  warning = false,
}: {
  title: string;
  items: string[];
  accent?: boolean;
  warning?: boolean;
}) {
  return (
    <div className="artifact-section">
      <h3>{title}</h3>
      <div className={accent ? "chips" : "artifact-list"}>
        {items.map((item) =>
          accent ? (
            <span className="chip" key={item}>{item}</span>
          ) : (
            <div className={warning ? "list-item warning" : "list-item"} key={item}>
              <span>{warning ? "!" : "·"}</span>{item}
            </div>
          ),
        )}
      </div>
    </div>
  );
}

function stageLabel(stage: ProjectStage) {
  return {
    intake: "准备中",
    clarification_required: "待补充",
    problem_frame_review: "待审批",
    problem_frame_approved: "已批准",
  }[stage];
}

