"use client";

import { useState, type FormEvent } from "react";
import type { ApiHealthStatus } from "../../app/api-status";

export interface AuthGateProps {
  readonly apiBase: string;
  readonly apiHealth: ApiHealthStatus;
  readonly loading: boolean;
  readonly error: string | null;
  readonly onCheckApi: () => Promise<void>;
  readonly onSubmit: (
    mode: "register" | "login",
    email: string,
    password: string,
  ) => Promise<void>;
}

export function AuthGate({
  apiBase,
  apiHealth,
  loading,
  error,
  onCheckApi,
  onSubmit,
}: AuthGateProps) {
  const [mode, setMode] = useState<"register" | "login">("login");
  const [showPassword, setShowPassword] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await onSubmit(
      mode,
      String(form.get("email") ?? ""),
      String(form.get("password") ?? ""),
    );
  }

  const healthLabel =
    apiHealth === "checking"
      ? "正在检查后端"
      : apiHealth === "online"
        ? "本地科研工作区 · 已连接"
        : "本地科研工作区 · 不可达";

  return (
    <div className="auth-layout">
      <header className="auth-topbar">
        <div className="auth-brand">
          <span className="brand-mark-outline" aria-hidden="true">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M9 3h6" />
              <path d="M10 3v6.5L5.2 18.2A2 2 0 0 0 7 21h10a2 2 0 0 0 1.8-2.8L14 9.5V3" />
              <path d="M7.5 16h9" />
            </svg>
          </span>
          <span className="auth-brand-title">HF 人因工程个人助手</span>
          <span className="auth-brand-divider" aria-hidden="true">·</span>
          <span className="auth-brand-sub">Research Workbench</span>
        </div>

        <div className={`api-health-pill ${apiHealth}`} role="status" title={apiBase}>
          <span className="api-health-dot" />
          <span>{healthLabel}</span>
          {apiHealth === "offline" && (
            <button
              className="health-retry-btn"
              disabled={loading}
              onClick={() => void onCheckApi()}
              type="button"
            >
              重试
            </button>
          )}
        </div>
      </header>

      <main className="auth-main">
        <section className="auth-panel" aria-labelledby="auth-title">
          <div className="auth-panel-header">
            <h1 id="auth-title">进入人因工程科研工作台</h1>
            <p>使用研究者账号访问受门控管理的研究项目、文献证据链与统计审计记录。</p>
          </div>

          <div className="auth-tabs" role="tablist" aria-label="认证模式">
            <button
              role="tab"
              type="button"
              aria-selected={mode === "login"}
              className={mode === "login" ? "auth-tab active" : "auth-tab"}
              onClick={() => setMode("login")}
            >
              账号登录
            </button>
            <button
              role="tab"
              type="button"
              aria-selected={mode === "register"}
              className={mode === "register" ? "auth-tab active" : "auth-tab"}
              onClick={() => setMode("register")}
            >
              创建研究者账号
            </button>
          </div>

          <div className="auth-notice" role="note">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 11v5" />
              <path d="M12 8h.01" />
            </svg>
            <span>仅当前本地工作区数据库凭据有效；切换工作树目录时请确认所连后端实例（{apiBase}）。</span>
          </div>

          <form className="auth-form" onSubmit={submit}>
            <div className="form-field">
              <label htmlFor="auth-email">研究机构邮箱</label>
              <input
                id="auth-email"
                autoComplete="email"
                name="email"
                placeholder="researcher@lab.edu.cn"
                required
                type="email"
              />
            </div>

            <div className="form-field">
              <label htmlFor="auth-password">访问密码</label>
              <div className="password-input-wrap">
                <input
                  id="auth-password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  minLength={12}
                  name="password"
                  placeholder="输入访问凭据"
                  required
                  type={showPassword ? "text" : "password"}
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label={showPassword ? "隐藏密码" : "显示密码"}
                >
                  {showPassword ? (
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M17.94 17.94A10.94 10.94 0 0 1 12 20c-7 0-11-8-11-8a21.8 21.8 0 0 1 5.06-5.94" />
                      <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a21.8 21.8 0 0 1-2.16 3.19" />
                      <path d="M1 1l22 22" />
                    </svg>
                  ) : (
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8Z" />
                      <circle cx="12" cy="12" r="3" />
                    </svg>
                  )}
                </button>
              </div>
              <small className="field-helper">至少 12 个字符；会话令牌仅存储在当前浏览器本地工作区。</small>
            </div>

            {error && (
              <div className="error-box" role="alert">
                <span>{error}</span>
              </div>
            )}

            <button className="primary-button auth-submit" disabled={loading} type="submit">
              {loading ? "正在验证…" : mode === "login" ? "登录工作台" : "创建并进入工作台"}
            </button>
          </form>
        </section>
      </main>

      <footer className="auth-footer">
        人因工程研究编排与证据治理工作台 · 所有阶段产物均需人工审批确认
      </footer>
    </div>
  );
}
