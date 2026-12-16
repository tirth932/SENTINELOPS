import { afterEach, describe, expect, it } from "vitest";

import { CONTINUATION_PROXY_TIMEOUT_MS, EVENT_PROXY_TIMEOUT_MS, QUESTION_PROXY_TIMEOUT_MS, apiBase, apiUrl } from "./internal-api";
import { API_PROXY_TIMEOUT_MS } from "./proxy-error";

describe("internal API target", () => {
  const previousBackend = process.env.BACKEND_URL;
  const previousInternal = process.env.API_INTERNAL_URL;

  afterEach(() => {
    if (previousBackend === undefined) delete process.env.BACKEND_URL;
    else process.env.BACKEND_URL = previousBackend;
    if (previousInternal === undefined) delete process.env.API_INTERNAL_URL;
    else process.env.API_INTERNAL_URL = previousInternal;
  });

  it("prefers the service binding and keeps the browser origin off the target", () => {
    process.env.BACKEND_URL = "http://api.internal:8000/";
    process.env.API_INTERNAL_URL = "http://localhost:8000";
    expect(apiBase()).toBe("http://api.internal:8000");
    const target = apiUrl("http://localhost:3000/api/v1/health", "/api/v1/health");
    expect(target).toBe("http://api.internal:8000/api/v1/health");
    expect(target).not.toContain("localhost:3000");
  });

  it("rejects a target that would call this Next.js route again", () => {
    process.env.BACKEND_URL = "http://localhost:3000";
    expect(() => apiUrl("http://localhost:3000/api/v1/health", "/api/v1/health")).toThrow("proxy_loop");
  });

  it("rejects a path that leaves the API prefix", () => {
    process.env.BACKEND_URL = "http://127.0.0.1:8000";
    expect(() => apiUrl("http://localhost:3000/api/v1/health", "/other")).toThrow("proxy_path");
    expect(() => apiUrl("http://localhost:3000/api/v1/health", "/api/v1/../secret")).toThrow("proxy_path");
  });

  it("waits long enough for a cold API and keeps continuation inside the function limit", () => {
    expect(API_PROXY_TIMEOUT_MS).toBe(50_000);
    expect(EVENT_PROXY_TIMEOUT_MS).toBeGreaterThan(API_PROXY_TIMEOUT_MS);
    expect(EVENT_PROXY_TIMEOUT_MS).toBeLessThan(60_000);
    expect(CONTINUATION_PROXY_TIMEOUT_MS).toBe(240_000);
    expect(CONTINUATION_PROXY_TIMEOUT_MS).toBeLessThanOrEqual(300_000);
    expect(QUESTION_PROXY_TIMEOUT_MS).toBeGreaterThan(API_PROXY_TIMEOUT_MS);
    expect(QUESTION_PROXY_TIMEOUT_MS).toBeLessThanOrEqual(60_000);
  });
});
