"use client";

import { useEffect, useState } from "react";

type JobStatus = "queued" | "running" | "succeeded" | "failed";

type JobProgressEvent = {
  sequence: number;
  progress: number;
  message: string;
  created_at: string;
};

type JobResultValue = string | number | boolean | null;

type BackgroundJob = {
  id: string;
  kind: string;
  owner_id: string;
  status: JobStatus;
  attempt: number;
  progress: number;
  message: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  result: Record<string, JobResultValue> | null;
  error: string | null;
  events: JobProgressEvent[];
};

type StreamState = "connecting" | "connected" | "reconnecting";

const statusLabels: Record<JobStatus, string> = {
  queued: "等待执行",
  running: "正在备份",
  succeeded: "备份完成",
  failed: "备份失败",
};

const messageLabels: Record<string, string> = {
  Queued: "已进入任务队列",
  Started: "任务已开始",
  Retrying: "原执行器失联，正在重新执行",
  "Preparing migration snapshot": "正在准备一致性快照",
  "Database snapshots created": "数据库快照已完成",
  "Documents exported": "文献附件已导出",
  "Datasets exported": "数据集已导出",
  "Manifest created": "校验清单已生成",
  "Archive created": "迁移压缩包已生成",
  Completed: "任务已完成",
  Failed: "任务执行失败",
  Interrupted: "后端重启，任务已中断",
};

function localizedMessage(message: string) {
  return messageLabels[message] ?? message;
}

function streamStateLabel(state: StreamState) {
  if (state === "connected") return "实时更新";
  if (state === "reconnecting") return "正在重新连接";
  return "正在连接";
}

function parseSseBlock(block: string) {
  let name = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    const separator = line.indexOf(":");
    const field = separator >= 0 ? line.slice(0, separator) : line;
    const value = separator >= 0 ? line.slice(separator + 1).trimStart() : "";
    if (field === "event") name = value;
    if (field === "data") data.push(value);
  }
  return data.length > 0 ? { name, data: data.join("\n") } : null;
}

function isAbortError(value: unknown) {
  return value instanceof DOMException && value.name === "AbortError";
}

function formatTime(value: string | null) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

async function responseError(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  return new Error(body?.detail ?? fallback);
}

export interface TaskCenterProps {
  readonly apiBase: string;
  readonly accessToken: string;
}

export function TaskCenter({
  apiBase,
  accessToken,
}: TaskCenterProps) {
  const [jobs, setJobs] = useState<BackgroundJob[]>([]);
  const [creating, setCreating] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [streamState, setStreamState] = useState<StreamState>("connecting");

  useEffect(() => {
    let active = true;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let controller: AbortController | null = null;

    async function connect() {
      controller = new AbortController();
      try {
        const response = await fetch(`${apiBase}/api/jobs/events`, {
          headers: {
            Accept: "text/event-stream",
            Authorization: `Bearer ${accessToken}`,
          },
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) {
          throw await responseError(response, "实时任务连接失败。");
        }
        if (!response.body) {
          throw new Error("浏览器没有提供实时响应流。");
        }
        setStreamState("connected");
        setError(null);
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (active) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          let boundary = buffer.indexOf("\n\n");
          while (boundary >= 0) {
            const block = buffer.slice(0, boundary);
            buffer = buffer.slice(boundary + 2);
            const event = parseSseBlock(block);
            if (event?.name === "jobs") {
              const nextJobs = JSON.parse(event.data) as BackgroundJob[];
              if (active) {
                setJobs(nextJobs);
                setError(null);
              }
            }
            boundary = buffer.indexOf("\n\n");
          }
        }
      } catch (caught) {
        if (active && !isAbortError(caught)) {
          setError(caught instanceof Error ? caught.message : "实时任务连接失败。");
        }
      } finally {
        if (active) {
          setStreamState("reconnecting");
          reconnectTimer = setTimeout(connect, 1500);
        }
      }
    }

    void connect();
    return () => {
      active = false;
      controller?.abort();
      if (reconnectTimer) clearTimeout(reconnectTimer);
    };
  }, [accessToken, apiBase]);

  const hasActiveJob = jobs.some(
    (job) => job.status === "queued" || job.status === "running",
  );

  async function createMigrationBundle() {
    setCreating(true);
    setError(null);
    try {
      const response = await fetch(`${apiBase}/api/jobs/migration-bundles`, {
        method: "POST",
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (!response.ok) {
        throw await responseError(response, "迁移备份创建失败。");
      }
      const created = (await response.json()) as BackgroundJob;
      setJobs((current) => [
        created,
        ...current.filter((job) => job.id !== created.id),
      ]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "迁移备份创建失败。");
    } finally {
      setCreating(false);
    }
  }

  async function downloadResult(job: BackgroundJob) {
    setDownloading(job.id);
    setError(null);
    try {
      const response = await fetch(`${apiBase}/api/jobs/${job.id}/result`, {
        headers: { Authorization: `Bearer ${accessToken}` },
        cache: "no-store",
      });
      if (!response.ok) {
        throw await responseError(response, "迁移备份下载失败。");
      }
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = String(
        job.result?.filename ?? `human-factors-migration-${job.id}.zip`,
      );
      anchor.click();
      URL.revokeObjectURL(objectUrl);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "迁移备份下载失败。");
    } finally {
      setDownloading(null);
    }
  }

  return (
    <section className="task-center" aria-labelledby="task-center-title">
      <div className="task-center-heading">
        <div>
          <h3 id="task-center-title">完整迁移快照</h3>
          <p>创建可校验的完整迁移包，并持续查看后台执行进度。</p>
        </div>
        <div className="task-center-actions">
          <span className={`stream-pill ${streamState}`}>{streamStateLabel(streamState)}</span>
          <button
            type="button"
            className="primary-button compact"
            disabled={creating || hasActiveJob}
            onClick={createMigrationBundle}
          >
            {creating
              ? "正在提交…"
              : hasActiveJob
                ? "备份进行中"
                : "立即创建快照备份"}
          </button>
        </div>
      </div>

      <div className="task-center-notice">
        迁移包包含账户、研究产物、PDF 和 CSV，请仅保存到受控位置。
      </div>

      {error && <div className="task-center-error">{error}</div>}

      {jobs.length === 0 ? (
        <div className="task-center-empty">
          <strong>还没有后台任务</strong>
          <span>创建首个完整备份后，进度和下载入口会显示在这里。</span>
        </div>
      ) : (
        <div className="task-list">
          {jobs.map((job) => (
            <article className={`task-card ${job.status}`} key={job.id}>
              <div className="task-card-heading">
                <div>
                  <span className={`task-status ${job.status}`}>
                    {statusLabels[job.status]}
                  </span>
                  <strong>完整迁移备份</strong>
                  {job.attempt > 1 && <small>第 {job.attempt} 次执行</small>}
                </div>
                <time className="mono-num" dateTime={job.created_at}>{formatTime(job.created_at)}</time>
              </div>

              <div className="task-progress-row">
                <div
                  className="task-progress"
                  role="progressbar"
                  aria-label="迁移备份进度"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={job.progress}
                >
                  <span style={{ width: `${job.progress}%` }} />
                </div>
                <strong className="mono-num">{job.progress}%</strong>
              </div>

              <div className="task-current-stage">
                <span>{localizedMessage(job.message)}</span>
                {job.status === "succeeded" && job.result && (
                  <small>
                    {Number(job.result.files ?? 0)} 个文件 ·{" "}
                    {Number(job.result.total_bytes ?? 0).toLocaleString("zh-CN")} 字节
                  </small>
                )}
              </div>

              {job.error && <div className="task-failure">{job.error}</div>}

              <details className="task-events">
                <summary>查看阶段记录（{job.events.length}）</summary>
                <ol>
                  {job.events.map((event) => (
                    <li key={event.sequence}>
                      <span>{event.progress}%</span>
                      <div>
                        <strong>{localizedMessage(event.message)}</strong>
                        <time dateTime={event.created_at}>
                          {formatTime(event.created_at)}
                        </time>
                      </div>
                    </li>
                  ))}
                </ol>
              </details>

              {job.status === "succeeded" && (
                <button
                  className="task-download"
                  type="button"
                  disabled={downloading === job.id}
                  onClick={() => downloadResult(job)}
                >
                  {downloading === job.id ? "正在准备下载…" : "下载迁移 ZIP"}
                </button>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
