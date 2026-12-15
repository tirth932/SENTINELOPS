/** One continuation request at a time. A 409 waits. Terminal polls do not call this. */

export type ContinuationGate = {
  inflight: boolean;
  waitUntil: number;
};

export function createContinuationGate(): ContinuationGate {
  return { inflight: false, waitUntil: 0 };
}

export function continuationDelay(status: number, retryAfterSeconds: number | null, now: number): number {
  if (status === 409) return now + (retryAfterSeconds ?? 3) * 1000;
  if (status === 0 || status >= 500) return now + 5_000;
  if (status >= 400) return Number.POSITIVE_INFINITY;
  return now;
}

export function continuationRetryMs(status: number, retryAfterSeconds: number | null): number | null {
  if (status === 409 || status === 0 || status >= 500) {
    return Math.max(0, continuationDelay(status, retryAfterSeconds, 0));
  }
  return null;
}

export function shouldContinue(needsContinuation: boolean, gate: ContinuationGate, now: number): boolean {
  return needsContinuation && !gate.inflight && now >= gate.waitUntil;
}
