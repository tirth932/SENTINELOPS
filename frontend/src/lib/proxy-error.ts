export const API_PROXY_TIMEOUT_MS = 8_000;

export function canAutomaticallyRetry(method: string, status: number): boolean {
  const verb = method.toUpperCase();
  if (verb !== "GET" && verb !== "HEAD") return false;
  return status === 0 || status === 503;
}

export function unavailableProxyResponse(): {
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
        message: "The API did not respond. It may be starting. Try again shortly.",
      },
    },
  };
}
