export type ApiHealthStatus = "checking" | "online" | "offline";

type HealthFetcher = (
  input: string,
  init?: RequestInit,
) => Promise<{ ok: boolean }>;


export async function checkApiHealth(
  apiBase: string,
  fetcher: HealthFetcher = fetch,
): Promise<ApiHealthStatus> {
  try {
    const response = await fetcher(`${apiBase}/api/health`, { cache: "no-store" });
    return response.ok ? "online" : "offline";
  } catch {
    return "offline";
  }
}


export function describeApiError(
  error: unknown,
  apiBase: string,
  fallback: string,
): string {
  if (error instanceof TypeError) {
    return `无法连接后端 ${apiBase}。请确认后端已经启动，然后重新加载页面。`;
  }
  return error instanceof Error ? error.message : fallback;
}
