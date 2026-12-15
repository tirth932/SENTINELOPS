import { describe, expect, it } from "vitest";

import { continuationDelay, continuationRetryMs, createContinuationGate, shouldContinue } from "./continuation";

describe("continuation gate", () => {
  it("posts only when work is eligible and no request is in flight", () => {
    const gate = createContinuationGate();
    expect(shouldContinue(false, gate, 1_000)).toBe(false);
    expect(shouldContinue(true, gate, 1_000)).toBe(true);
    gate.inflight = true;
    expect(shouldContinue(true, gate, 1_000)).toBe(false);
  });

  it("waits after a retryable response", () => {
    const gate = createContinuationGate();
    gate.waitUntil = continuationDelay(409, 3, 1_000);
    expect(shouldContinue(true, gate, 1_000)).toBe(false);
    expect(shouldContinue(true, gate, 4_000)).toBe(true);
  });

  it("backs off on a server failure and does not retry a rejection", () => {
    const gate = createContinuationGate();
    expect(continuationDelay(503, null, 0)).toBe(5_000);
    expect(continuationDelay(200, null, 10)).toBe(10);
    gate.waitUntil = continuationDelay(422, null, 1_000);
    expect(shouldContinue(true, gate, 1_000)).toBe(false);
    expect(shouldContinue(true, gate, 60_000)).toBe(false);
  });

  it("retries a proxy failure without waiting for another successful read", () => {
    expect(continuationRetryMs(503, null)).toBe(5_000);
    expect(continuationRetryMs(0, null)).toBe(5_000);
    expect(continuationRetryMs(409, 3)).toBe(3_000);
    expect(continuationRetryMs(422, null)).toBeNull();
  });
});
