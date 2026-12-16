export const API_PROXY_TIMEOUT_MS = 50_000;

export function canAutomaticallyRetry(method: string, status: number): boolean {
  const verb = method.toUpperCase();
  if (verb !== "GET" && verb !== "HEAD") return false;
  return status === 0 || status === 503;
}

export function proxyFailureCategory(error: unknown): "timeout" | "network" {
  const name = error instanceof Error ? error.name : "";
  if (name === "TimeoutError" || name === "AbortError") return "timeout";
  return "network";
}

export function unavailableProxyResponse(category: "timeout" | "network" | "startup" = "startup"): {
  status: 503;
  retryAfter: string;
  body: { error: { code: string; message: string } };
} {
  return {
    status: 503,
    retryAfter: "15",
    body: {
      error: {
        code: "api_unavailable",
        message:
          category === "timeout"
            ? "The API did not respond in time. It may be busy or starting. Try again shortly."
            : category === "network"
              ? "The API could not be reached. Try again shortly."
              : "The API did not respond. It may be starting. Try again shortly.",
      },
    },
  };
}
