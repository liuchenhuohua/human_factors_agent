"use client";

import { useEffect } from "react";
import { TaskCenter } from "../../app/task-center";

export interface AdminBackupDrawerProps {
  readonly open: boolean;
  readonly apiBase: string;
  readonly accessToken: string;
  readonly onClose: () => void;
}

export function AdminBackupDrawer({
  open,
  apiBase,
  accessToken,
  onClose,
}: AdminBackupDrawerProps) {
  useEffect(() => {
    if (!open) return;
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside
        className="drawer-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="admin-drawer-title"
        onClick={(event) => event.stopPropagation()}
      >
        <header className="drawer-header">
          <div>
            <h2 id="admin-drawer-title">数据库备份与运维</h2>
            <p>仅管理员角色可见 · 用于本地或部署环境的迁移快照与后台任务追踪。</p>
          </div>
          <button
            type="button"
            className="secondary-button inline-btn"
            onClick={onClose}
          >
            关闭
          </button>
        </header>

        <div className="drawer-body">
          <TaskCenter apiBase={apiBase} accessToken={accessToken} />
        </div>

        <footer className="drawer-footer">
          所有备份与导出操作均受管理员权限校验，并保留后台执行轨迹记录。
        </footer>
      </aside>
    </div>
  );
}
