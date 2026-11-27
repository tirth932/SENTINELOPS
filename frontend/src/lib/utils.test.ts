import { describe, expect, it } from "vitest";
import { formatDuration, severityClass } from "./utils";

describe("formatDuration", () => {
  it("formats missing and short values", () => {
    expect(formatDuration(null)).toBe("—");
    expect(formatDuration(12)).toBe("12s");
    expect(formatDuration(120)).toBe("2m");
    expect(formatDuration(3660)).toBe("1h 1m");
  });
});

describe("severityClass", () => {
  it("uses the critical token for critical", () => {
    expect(severityClass("critical")).toContain("text-critical");
    expect(severityClass("low")).toContain("text-muted");
  });
});
