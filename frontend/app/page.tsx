"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  checkApiHealth,
  describeApiError,
  type ApiHealthStatus,
} from "./api-status";
import { AuthGate } from "../components/auth/AuthGate";
import { AdminBackupDrawer } from "../components/drawers/AdminBackupDrawer";
import { AuditMetadataStrip } from "../components/shell/AuditMetadataStrip";
import { NewResearchPanel } from "../components/shell/NewResearchPanel";
import { SidebarRail } from "../components/shell/SidebarRail";
import { StageStepper } from "../components/shell/StageStepper";
import { Stage1ProblemFraming } from "../components/stages/Stage1ProblemFraming";
import { Stage2EvidenceReview } from "../components/stages/Stage2EvidenceReview";
import { Stage3ExperimentPrep } from "../components/stages/Stage3ExperimentPrep";
import { Stage4DataAnalysis } from "../components/stages/Stage4DataAnalysis";
import { Stage5Recommendations } from "../components/stages/Stage5Recommendations";
import {
  computeAuditTelemetry,
  computeCurrentStep,
  computeStageSteps,
} from "../lib/stage-telemetry";
import {
  STAGE_TITLES,
  stageLabel,
  type AnalysisPlanContent,
  type AnalysisWorkspace,
  type AuthSession,
  type DataContractContent,
  type DatasetRegistry,
  type DatasetVersion,
  type EvidenceAppraisalContent,
  type EvidenceItemContent,
  type EvidenceReview,
  type EvidenceSynthesisContent,
  type ExperimentPlan,
  type ExperimentPlanContent,
  type PowerAnalysisRequest,
  type ProblemFrameContent,
  type Project,
  type ProjectSummary,
  type ProjectWorkspaceSnapshot,
  type RecommendationReport,
  type RecommendationReportContent,
  type SearchPlanContent,
  type StudyPreparation,
  type UserAccount,
} from "../lib/types";

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export default function Home() {
  const [project, setProject] = useState<Project | null>(null);
  const [evidence, setEvidence] = useState<EvidenceReview | null>(null);
  const [experimentPlan, setExperimentPlan] = useState<ExperimentPlan | null>(null);
  const [preparation, setPreparation] = useState<StudyPreparation | null>(null);
  const [datasetRegistry, setDatasetRegistry] = useState<DatasetRegistry | null>(null);
  const [analysisWorkspace, setAnalysisWorkspace] = useState<AnalysisWorkspace | null>(null);
  const [recommendationReport, setRecommendationReport] =
    useState<RecommendationReport | null>(null);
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
  const [currentEtag, setCurrentEtag] = useState<string | null>(null);
  const [lastProjectId, setLastProjectId] = useState<string | null>(null);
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
      !["GET", "HEAD", "OPTIONS"].includes(method) &&
      /\/api\/projects\/[0-9a-f-]+(?:\/|$)/i.test(String(input));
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
      setCurrentEtag(responseRevision);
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
        throw new Error(body?.detail ?? "登录失败，请检查输入。");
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
    setLastProjectId(null);
    setShowAdmin(false);
    resetWorkspaceState();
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
    setCurrentEtag(null);
    workspaceRevision.current = null;
  }

  function startNewProject() {
    if (project) setLastProjectId(project.id);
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
      if (lastProjectId === summary.id) setLastProjectId(null);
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
    setCurrentEtag(null);
    try {
      const response = await authorizedFetch(
        `${apiBase}/api/projects/${projectId}/workspace`,
      );
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail ?? "项目恢复失败。");
      }
      const workspace = (await response.json()) as ProjectWorkspaceSnapshot;
      setProject(workspace.project);
      setLastProjectId(workspace.project.id);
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
      setLastProjectId(updated.id);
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
    const updated = await requestProject(`/api/projects/${project.id}/problem-frame`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(content),
    });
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
    await requestEvidence(
      `/api/projects/${project.id}/evidence/search-plan/regenerate`,
      { method: "POST" },
    );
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
    const updated = await requestDatasets(
      `/api/projects/${project.id}/datasets/${datasetId}`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, note: note.trim() || null }),
      },
    );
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
    const updated = await requestAnalysis(
      `/api/projects/${project.id}/analysis/result`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, note: note.trim() || null }),
      },
    );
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
    const updated = await requestRecommendations(
      `/api/projects/${project.id}/recommendations`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, status, note: note.trim() || null }),
      },
    );
    if (updated) await refreshWorkspaces();
  }

  if (!authReady) {
    return (
      <main className="auth-loading-shell">
        <div className="skeleton-card">
          <div className="skeleton-line short" />
          <div className="skeleton-line" />
          <p className="auth-loading-text">正在恢复安全会话…</p>
        </div>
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

  const workspaceInput = {
    project,
    evidence,
    experimentPlan,
    preparation,
    datasetRegistry,
    analysisWorkspace,
    recommendationReport,
  };
  const currentStep = computeCurrentStep(workspaceInput);
  const activeStep = viewStage !== null && viewStage <= currentStep ? viewStage : currentStep;
  const isViewingPast = activeStep < currentStep;
  const stageSteps = computeStageSteps(workspaceInput, activeStep);
  const auditTelemetry = computeAuditTelemetry(activeStep, workspaceInput, currentEtag);

  function selectStep(index: number) {
    if (index > currentStep) return;
    setViewStage(index === currentStep ? null : index);
    setEditing(false);
  }

  const fallbackReturnId =
    lastProjectId && projectSummaries.some((item) => item.id === lastProjectId)
      ? lastProjectId
      : projectSummaries[0]?.id ?? null;

  return (
    <div className="app-shell">
      <SidebarRail
        projects={projectSummaries}
        activeProjectId={project?.id ?? null}
        isCreatingNew={!project}
        loading={loading}
        currentUser={currentUser}
        showAdmin={showAdmin}
        onNewProject={startNewProject}
        onOpenProject={loadWorkspace}
        onDeleteProject={deleteProject}
        onToggleAdmin={() => setShowAdmin((open) => !open)}
        onLogout={logout}
      />

      <main className="content">
        {error && (
          <div className="error-box floating-error" role="alert">
            <span>{error}</span>
            <div className="error-actions">
              {revisionConflict && project && (
                <button
                  type="button"
                  onClick={() => void loadWorkspace(project.id)}
                >
                  重新加载最新项目
                </button>
              )}
              <button
                type="button"
                onClick={() => setError(null)}
                aria-label="关闭提示"
              >
                关闭
              </button>
            </div>
          </div>
        )}

        {!project ? (
          <NewResearchPanel
            loading={loading}
            canReturn={Boolean(fallbackReturnId)}
            onReturn={() => {
              if (fallbackReturnId) void loadWorkspace(fallbackReturnId);
            }}
            onSubmit={createProject}
          />
        ) : (
          <>
            <header className="project-header">
              <div className="project-header-meta">
                <h1 className="project-title">{project.intake.name}</h1>
                <p className="project-subtitle">
                  {project.intake.population} · {project.intake.context}
                </p>
              </div>
              <span className={`badge ${project.stage}`}>
                {stageLabel(project.stage)}
              </span>
            </header>

            <StageStepper steps={stageSteps} onSelect={selectStep} />
            <AuditMetadataStrip telemetry={auditTelemetry} />

            <section className="panel result-panel">
              <div className="panel-heading">
                <div className="panel-heading-title">
                  <span className="section-kicker mono-num">
                    STAGE {String(activeStep + 1).padStart(2, "0")} / 0{STAGE_TITLES.length}
                  </span>
                  <h2>{STAGE_TITLES[activeStep]}</h2>
                </div>
                {isViewingPast && <span className="badge review-mode">回顾模式</span>}
              </div>

              {isViewingPast && (
                <div className="past-notice">
                  <span>你正在复查已完成阶段；上游修订将触发下游过期标记。</span>
                  <button type="button" onClick={() => selectStep(currentStep)}>
                    回到当前阶段 →
                  </button>
                </div>
              )}

              {activeStep === 0 && (
                <Stage1ProblemFraming
                  project={project}
                  answers={answers}
                  editing={editing}
                  revisionFeedback={revisionFeedback}
                  loading={loading}
                  onAnswer={(id, value) =>
                    setAnswers((current) => ({ ...current, [id]: value }))
                  }
                  onSubmitClarifications={submitClarifications}
                  onStartEdit={() => setEditing(true)}
                  onCancelEdit={() => setEditing(false)}
                  onSaveEdit={saveEdit}
                  onApprove={approveProblemFrame}
                  onRevisionFeedbackChange={setRevisionFeedback}
                  onRequestRevision={requestRevision}
                  onReopen={reopenProblemFrame}
                  onGoNext={currentStep >= 1 ? () => selectStep(1) : undefined}
                />
              )}

              {activeStep === 1 && (
                <Stage2EvidenceReview
                  project={project}
                  evidence={evidence}
                  experimentPlan={experimentPlan}
                  loading={loading}
                  onStartEvidence={startEvidenceReview}
                  onRegenerateSearchPlan={regenerateSearchPlan}
                  onConfirmSearchPlan={confirmSearchPlan}
                  onApproveSearchPlan={approveSearchPlan}
                  onReopenSearchPlan={reopenSearchPlan}
                  onScreen={screenCandidate}
                  onUpload={uploadEvidenceDocument}
                  onReview={reviewEvidenceItem}
                  onAppraise={appraiseEvidenceItem}
                  onReviewAppraisal={reviewAppraisal}
                  onGenerateSynthesis={generateSynthesis}
                  onReviewSynthesis={reviewSynthesis}
                  onStartExperimentPlan={startExperimentPlan}
                />
              )}

              {activeStep === 2 && (
                <Stage3ExperimentPrep
                  experimentPlan={experimentPlan}
                  matrix={evidence?.synthesis?.matrix ?? []}
                  preparation={preparation}
                  loading={loading}
                  onReviewExperimentPlan={reviewExperimentPlan}
                  onRegenerateExperimentPlan={startExperimentPlan}
                  onCalculatePower={calculatePower}
                  onReviewPower={reviewPower}
                  onGenerateContract={generateDataContract}
                  onReviewContract={reviewDataContract}
                  onDownloadTemplate={downloadDataTemplate}
                />
              )}

              {activeStep === 3 && (
                <Stage4DataAnalysis
                  preparation={preparation}
                  datasetRegistry={datasetRegistry}
                  analysisWorkspace={analysisWorkspace}
                  loading={loading}
                  onUploadDataset={uploadDataset}
                  onReviewDataset={reviewDataset}
                  onDownloadDataset={downloadDatasetSource}
                  onGenerateAnalysisPlan={generateAnalysisPlan}
                  onReviewAnalysisPlan={reviewAnalysisPlan}
                  onExecuteAnalysis={executeAnalysis}
                  onReviewAnalysisResult={reviewAnalysisResult}
                />
              )}

              {activeStep === 4 && (
                <Stage5Recommendations
                  report={recommendationReport}
                  loading={loading}
                  exporting={exporting}
                  onGenerate={generateRecommendations}
                  onReview={reviewRecommendations}
                  onExport={downloadDecisionPackage}
                />
              )}

              <nav className="stage-nav" aria-label="阶段切换">
                <button
                  type="button"
                  className="secondary-button inline-btn"
                  disabled={activeStep === 0}
                  title={activeStep === 0 ? "当前已位于第一阶段" : undefined}
                  onClick={() => selectStep(activeStep - 1)}
                >
                  {activeStep === 0
                    ? "无上一阶段（01 问题界定）"
                    : `← 返回：0${activeStep} ${STAGE_TITLES[activeStep - 1]}`}
                </button>
                <button
                  type="button"
                  className="secondary-button inline-btn"
                  disabled={activeStep >= currentStep}
                  title={
                    activeStep >= currentStep && activeStep < STAGE_TITLES.length - 1
                      ? "请先批准当前阶段以解锁下一阶段"
                      : undefined
                  }
                  onClick={() => selectStep(activeStep + 1)}
                >
                  {activeStep >= STAGE_TITLES.length - 1
                    ? "全流程 05/05 闭环"
                    : `下一阶段：0${activeStep + 2} ${STAGE_TITLES[activeStep + 1]} →`}
                </button>
              </nav>
            </section>
          </>
        )}
      </main>

      {currentUser.is_admin && (
        <AdminBackupDrawer
          open={showAdmin}
          apiBase={apiBase}
          accessToken={accessToken}
          onClose={() => setShowAdmin(false)}
        />
      )}
    </div>
  );
}
