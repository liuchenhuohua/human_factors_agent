export type ProjectStage =
  | "intake"
  | "clarification_required"
  | "problem_frame_review"
  | "problem_frame_approved";

export type ClarificationQuestion = {
  id: string;
  prompt: string;
  rationale: string;
};

export type GenerationMetadata = {
  generator: string;
  model: string | null;
  prompt_version: string;
  generated_at: string;
};

export type ProblemFrameContent = {
  research_question: string;
  human_factors_constructs: string[];
  candidate_outcomes: string[];
  assumptions: string[];
  uncertainties: string[];
};

export type ProblemFrame = ProblemFrameContent & {
  generation: GenerationMetadata;
};

export type Project = {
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

export type SearchPlanContent = {
  query: string;
  keywords: string[];
  inclusion_criteria: string[];
  exclusion_criteria: string[];
  from_year: number | null;
  until_year: number | null;
  max_results: number;
};

export type SearchPlan = SearchPlanContent & {
  generation: GenerationMetadata;
};

export type LiteratureCandidate = {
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

export type EvidenceDocument = {
  id: string;
  candidate_id: string;
  filename: string;
  byte_size: number;
  sha256: string;
  page_count: number;
};

export type SourceExcerpt = {
  page_number: number;
  text: string;
  relevance: string;
};

export type EvidenceItemContent = {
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

export type EvidenceItem = EvidenceItemContent & {
  id: string;
  candidate_id: string;
  document_id: string;
  status: "pending_review" | "approved" | "needs_revision";
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

export type ReviewStatus = "pending_review" | "approved" | "needs_revision";
export type AppraisalConcern = "low" | "some_concerns" | "high" | "unclear";
export type AppraisalConfidence = "high" | "moderate" | "low" | "unclear";

export type AppraisalJudgment = {
  concern: AppraisalConcern;
  rationale: string;
};

export type EvidenceAppraisalContent = {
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

export type EvidenceAppraisal = EvidenceAppraisalContent & {
  id: string;
  evidence_item_id: string;
  status: ReviewStatus;
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

export type EvidenceMatrixRow = {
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

export type SynthesisClaim = {
  statement: string;
  evidence_item_ids: string[];
  confidence: AppraisalConfidence;
  rationale: string;
};

export type EvidenceSynthesisContent = {
  matrix: EvidenceMatrixRow[];
  consistent_findings: SynthesisClaim[];
  conflicting_findings: SynthesisClaim[];
  evidence_gaps: string[];
  transferability_notes: string[];
  cautions: string[];
};

export type EvidenceSynthesis = EvidenceSynthesisContent & {
  id: string;
  status: ReviewStatus;
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

export type EvidenceReview = {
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

export type ExperimentStatus = "pending_review" | "approved" | "needs_revision" | "stale";
export type ExperimentDesignType =
  | "undecided"
  | "within_subjects"
  | "between_subjects"
  | "mixed"
  | "quasi_experimental";
export type VariableRole =
  | "independent"
  | "dependent"
  | "control"
  | "covariate"
  | "manipulation_check";

export type ExperimentPlanContent = {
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

export type ExperimentPlan = ExperimentPlanContent & {
  id: string;
  project_id: string;
  source_synthesis_id: string;
  status: ExperimentStatus;
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

export type PreparationStatus = "pending_review" | "approved" | "needs_revision" | "stale";
export type PowerTestType = "independent_t" | "paired_t" | "one_way_anova" | "correlation";

export type PowerAnalysisRequest = {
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

export type PowerScenario = {
  effect_size: number;
  target_power: number;
  nominal_total_n: number;
  adjusted_total_n: number;
  nominal_per_group: number[];
  adjusted_per_group: number[];
};

export type PowerAnalysis = {
  id: string;
  request: PowerAnalysisRequest;
  primary_result: PowerScenario;
  sensitivity_results: PowerScenario[];
  method: string;
  package_versions: Record<string, string>;
  status: PreparationStatus;
  reviewer_note: string | null;
};

export type DataField = {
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

export type DataContractContent = {
  row_grain: string;
  primary_key_fields: string[];
  fields: DataField[];
  collection_notes: string[];
};

export type DataContract = DataContractContent & {
  id: string;
  status: PreparationStatus;
  reviewer_note: string | null;
};

export type StudyPreparation = {
  project_id: string;
  power_analysis: PowerAnalysis | null;
  data_contract: DataContract | null;
};

export type DatasetStatus =
  | "validation_failed"
  | "pending_review"
  | "analysis_ready"
  | "needs_revision"
  | "stale";

export type QualityIssue = {
  code: string;
  severity: "error" | "warning";
  message: string;
  field_key: string | null;
  occurrence_count: number;
  row_numbers: number[];
};

export type FieldQualitySummary = {
  field_key: string;
  missing_count: number;
  missing_rate: number;
  invalid_count: number;
  distinct_count: number;
};

export type DataQualityReport = {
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

export type DatasetVersion = {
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

export type DatasetRegistry = {
  project_id: string;
  datasets: DatasetVersion[];
  active_dataset_id: string | null;
};

export type AnalysisStatus = "pending_review" | "approved" | "needs_revision" | "stale";
export type AnalysisTestType = "welch_t" | "paired_t" | "one_way_anova" | "pearson_correlation";

export type AnalysisPlanContent = {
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

export type StatisticalAnalysisPlan = AnalysisPlanContent & {
  id: string;
  status: AnalysisStatus;
  reviewer_note: string | null;
};

export type AnalysisResult = {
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

export type AnalysisWorkspace = {
  project_id: string;
  plan: StatisticalAnalysisPlan | null;
  result: AnalysisResult | null;
};

export type RecommendationStatus = "pending_review" | "approved" | "needs_revision" | "stale";
export type RecommendationConfidence = "high" | "moderate" | "low" | "unclear";

export type HumanFactorsConclusion = {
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

export type HumanFactorsRecommendation = {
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

export type RecommendationReportContent = {
  executive_summary: string;
  conclusions: HumanFactorsConclusion[];
  recommendations: HumanFactorsRecommendation[];
  implementation_sequence: string[];
  monitoring_plan: string[];
  report_limitations: string[];
};

export type RecommendationReport = RecommendationReportContent & {
  id: string;
  status: RecommendationStatus;
  generation: GenerationMetadata;
  reviewer_note: string | null;
};

export type ProjectSummary = {
  id: string;
  name: string;
  stage: ProjectStage;
  current_step: string;
  completion_percent: number;
  final_report_status: RecommendationStatus | null;
  updated_at: string;
};

export type ProjectWorkspaceSnapshot = {
  project: Project;
  evidence: EvidenceReview | null;
  experiment_plan: ExperimentPlan | null;
  preparation: StudyPreparation | null;
  datasets: DatasetRegistry | null;
  analysis: AnalysisWorkspace | null;
  recommendation_report: RecommendationReport | null;
  retrieved_at: string;
};

export type UserAccount = {
  id: string;
  email: string;
  is_admin: boolean;
  created_at: string;
};

export type AuthSession = {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
  user: UserAccount;
};

export const STAGE_TITLES = ["问题界定", "文献证据", "实验设计", "数据分析", "人因建议"] as const;

export function stageLabel(stage: ProjectStage): string {
  return {
    intake: "准备中",
    clarification_required: "待补充",
    problem_frame_review: "待审批",
    problem_frame_approved: "已批准",
  }[stage];
}

export function reviewStatusLabel(status: ReviewStatus): string {
  return status === "approved" ? "已批准" : status === "needs_revision" ? "需修订" : "待复核";
}

export function confidenceLabel(confidence: AppraisalConfidence): string {
  return {
    high: "高",
    moderate: "中等",
    low: "低",
    unclear: "信息不足",
  }[confidence];
}

export function preparationStatusLabel(status: PreparationStatus): string {
  return {
    pending_review: "待复核",
    approved: "已批准",
    needs_revision: "需修订",
    stale: "已过期",
  }[status];
}

export function datasetStatusLabel(status: DatasetStatus): string {
  return {
    validation_failed: "校验未通过",
    pending_review: "待人工复核",
    analysis_ready: "分析就绪",
    needs_revision: "需修订",
    stale: "已过期",
  }[status];
}

export function analysisStatusLabel(status: AnalysisStatus): string {
  return {
    pending_review: "待复核",
    approved: "已批准",
    needs_revision: "需修订",
    stale: "已过期",
  }[status];
}

export function recommendationStatusLabel(status: RecommendationStatus): string {
  return {
    pending_review: "待复核",
    approved: "已批准",
    needs_revision: "需修订",
    stale: "已过期",
  }[status];
}

export function recommendationPriorityLabel(priority: HumanFactorsRecommendation["priority"]): string {
  return { critical: "关键", high: "高", medium: "中", low: "低" }[priority];
}

export function formatStatistic(value: number): string {
  return Math.abs(value) >= 1000 || (Math.abs(value) > 0 && Math.abs(value) < 0.001)
    ? value.toExponential(3)
    : value.toFixed(3);
}

export function formatPValue(value: number): string {
  return value < 0.0001 ? value.toExponential(2) : value.toFixed(4);
}
