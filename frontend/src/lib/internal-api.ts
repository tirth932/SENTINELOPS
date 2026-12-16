import { unavailableProxyResponse } from "@/lib/proxy-error";

export const EVENT_PROXY_TIMEOUT_MS = 58_000;
export const CONTINUATION_PROXY_TIMEOUT_MS = 240_000;
export const QUESTION_PROXY_TIMEOUT_MS = 55_000;

export function apiBase(): string {
  const configured = (process.env.BACKEND_URL || process.env.API_INTERNAL_URL || "").trim();
  if (!configured) return "http://localhost:8000";
  return configured.replace(/\/$/, "");
}

export function apiUrl(requestUrl: string, suffix: string): string {
  const base = apiBase();
  const incoming = new URL(requestUrl);
  const target = new URL(base);
  if (target.host === incoming.host) {
    throw new Error("proxy_loop");
  }
  const path = suffix.startsWith("/") ? suffix : `/${suffix}`;
  if (!path.startsWith("/api/v1/") || path.split("/").includes("..")) {
    throw new Error("proxy_path");
  }
  return `${base}${path}`;
}

export function proxyUnavailable(requestId: string) {
  const unavailable = unavailableProxyResponse();
  return {
    status: unavailable.status,
    body: unavailable.body,
    headers: {
      "retry-after": unavailable.retryAfter,
      "x-request-id": requestId,
    },
  };
}
