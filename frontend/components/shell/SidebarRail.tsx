"use client";

import type { ProjectSummary, UserAccount } from "../../lib/types";

export interface SidebarRailProps {
  readonly projects: ProjectSummary[];
  readonly activeProjectId: string | null;
  readonly isCreatingNew: boolean;
  readonly loading: boolean;
  readonly currentUser: UserAccount;
  readonly showAdmin: boolean;
  readonly onNewProject: () => void;
  readonly onOpenProject: (projectId: string) => Promise<void>;
  readonly onDeleteProject: (project: ProjectSummary) => Promise<void>;
  readonly onToggleAdmin: () => void;
  readonly onLogout: () => Promise<void>;
}

function formatUpdatedAt(raw: string): string {
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  })
    .format(parsed)
    .replaceAll("/", "-");
}

export function SidebarRail({
  projects,
  activeProjectId,
  isCreatingNew,
  loading,
  currentUser,
  showAdmin,
  onNewProject,
  onOpenProject,
  onDeleteProject,
  onToggleAdmin,
  onLogout,
}: SidebarRailProps) {
  return (
    <aside className="sidebar" aria-label="工作区导航">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
            <path d="M9 3h6" />
            <path d="M10 3v6.5L5.2 18.2A2 2 0 0 0 7 21h10a2 2 0 0 0 1.8-2.8L14 9.5V3" />
            <path d="M7.5 16h9" />
          </svg>
        </span>
        <div className="brand-text">
          <strong>HF 人因工程个人助手</strong>
          <small>Research Workbench</small>
        </div>
      </div>

      <button
        type="button"
        className={isCreatingNew ? "new-project-button active" : "new-project-button"}
        onClick={onNewProject}
        aria-current={isCreatingNew ? "page" : undefined}
      >
        <span aria-hidden="true">＋</span>
        <span>新建研究项目</span>
      </button>

      <section className="project-history" aria-label="持续工作区">
        <div className="project-history-heading">
          <span>持续工作区</span>
          <small className="mono-num">{projects.length}</small>
        </div>

        {projects.length === 0 ? (
          <p className="project-history-empty">
            暂无研究项目。点击上方「新建研究项目」启动首个问题界定。
          </p>
        ) : (
          <ul className="project-history-list">
            {projects.map((item) => {
              const active = item.id === activeProjectId;
              const stepRatio = `${Math.round(item.completion_percent)}%`;
              return (
                <li
                  className={active ? "project-card active" : "project-card"}
                  key={item.id}
                >
                  <button
                    type="button"
                    className="project-open"
                    disabled={loading || active}
                    onClick={() => void onOpenProject(item.id)}
                    aria-current={active ? "true" : undefined}
                  >
                    <strong>{item.name}</strong>
                    <span className="project-meta-row">
                      <span className="project-step">{item.current_step}</span>
                      <span className="project-pct mono-num">{stepRatio}</span>
                    </span>
                    <span
                      className="project-progress"
                      aria-label={`完成度 ${item.completion_percent}%`}
                    >
                      <span style={{ width: `${item.completion_percent}%` }} />
                    </span>
                    <small className="mono-num">{formatUpdatedAt(item.updated_at)}</small>
                  </button>
                  <button
                    type="button"
                    className="project-delete"
                    disabled={loading}
                    onClick={() => void onDeleteProject(item)}
                    aria-label={`删除项目 ${item.name}`}
                    title="删除项目"
                  >
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M3 6h18" />
                      <path d="M8 6V4h8v2" />
                      <path d="M19 6l-1 14H6L5 6" />
                    </svg>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <div className="sidebar-footer">
        <div className="account-role-row">
          <span className="role-label">
            {currentUser.is_admin ? "管理员视图" : "研究员视图"}
          </span>
          {currentUser.is_admin && <span className="role-badge mono-num">ADMIN</span>}
        </div>
        <div className="account-line" title={currentUser.email}>
          <span className="status-dot" aria-hidden="true" />
          <span>{currentUser.email}</span>
        </div>
        <div className="sidebar-footer-actions">
          {currentUser.is_admin && (
            <button
              type="button"
              className={showAdmin ? "ghost-button active" : "ghost-button"}
              onClick={onToggleAdmin}
              title="仅管理员可见：数据库备份与后台任务"
            >
              备份与运维
            </button>
          )}
          <button
            type="button"
            className="ghost-button"
            onClick={() => void onLogout()}
          >
            退出登录
          </button>
        </div>
      </div>
    </aside>
  );
}
