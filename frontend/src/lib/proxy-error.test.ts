import { describe, expect, it } from "vitest";
import { API_PROXY_TIMEOUT_MS, canAutomaticallyRetry, unavailableProxyResponse } from "./proxy-error";

describe("unavailableProxyResponse", () => {
  it("returns one controlled response and does not describe a retry loop", () => {
    const response = unavailableProxyResponse();
    expect(response.status).toBe(503);
    expect(response.retryAfter).toBe("15");
    expect(response.body.error.code).toBe("api_unavailable");
    expect(API_PROXY_TIMEOUT_MS).toBeLessThan(10_000);
    expect(JSON.stringify(response)).not.toContain("NEXT_PUBLIC_");
  });
});

describe("canAutomaticallyRetry", () => {
  it("retries only read requests that the proxy marked unavailable", () => {
    expect(canAutomaticallyRetry("GET", 503)).toBe(true);
    expect(canAutomaticallyRetry("HEAD", 0)).toBe(true);
    expect(canAutomaticallyRetry("POST", 503)).toBe(false);
    expect(canAutomaticallyRetry("PATCH", 503)).toBe(false);
    expect(canAutomaticallyRetry("DELETE", 0)).toBe(false);
    expect(canAutomaticallyRetry("GET", 500)).toBe(false);
    expect(canAutomaticallyRetry("GET", 401)).toBe(false);
  });
});
