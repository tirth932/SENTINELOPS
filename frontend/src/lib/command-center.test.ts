import { describe, expect, it } from "vitest";
import { getAttentionItems, getStatusBreakdown, filterIncidents, quickStartSteps, relativeAge } from "./command-center";
import type { IncidentBrief } from "./types";

function incident(partial: Partial<IncidentBrief> & Pick<IncidentBrief, "id" | "status">): IncidentBrief {
  return {
    public_id: "INC-1",
    title: "Payment errors",
    severity: "medium",
    service: "Payment Service",
    detected_at: "2026-11-25T12:00:00.000Z",
    data_origin: "simulated",
    scenario_key: "bad_deploy",
    ...partial,
  };
}

const now = Date.parse("2026-11-25T12:10:00.000Z");

describe("getAttentionItems", () => {
  it("returns nothing when there is no data", () => {
    expect(getAttentionItems([], 0, now)).toEqual([]);
  });

  it("puts a pending approval first and names the incident", () => {
    const items = getAttentionItems(
      [incident({ id: "a", status: "awaiting_approval", title: "Roll back payment-service" })],
      1,
      now,
    );
    expect(items[0]?.kind).toBe("approval");
    expect(items[0]?.sentence).toMatch(/waiting for your approval/);
    expect(items[0]?.action).toBe("Review approval");
    expect(items[0]?.publicId).toBe("INC-1");
  });

  it("adds a summary row when more approvals exist than the loaded list", () => {
    const items = getAttentionItems([], 3, now);
    expect(items).toHaveLength(1);
    expect(items[0]?.sentence).toBe("3 approvals are waiting");
    expect(items[0]?.incidentId).toBe("");
  });

  it("lists a failed run and a critical open incident without duplicating an approval", () => {
    const items = getAttentionItems(
      [
        incident({ id: "fail", status: "failed", title: "Cache restart" }),
        incident({ id: "crit", status: "new", severity: "critical", title: "Checkout down" }),
        incident({ id: "ok", status: "resolved", severity: "critical", title: "Closed" }),
      ],
      0,
      now,
    );
    expect(items.map((item) => item.kind)).toEqual(["failed", "critical"]);
    expect(items.find((item) => item.kind === "critical")?.sentence).toMatch(/critical/);
  });

  it("survives missing timestamps and unknown fields", () => {
    const items = getAttentionItems(
      [incident({ id: "x", status: "investigating", detected_at: "", title: "Look at payments" })],
      0,
      now,
    );
    expect(items[0]?.ageLabel).toBe("");
    expect(items[0]?.action).toBe("Watch live");
  });
});

describe("getStatusBreakdown", () => {
  it("is empty when every count is zero", () => {
    expect(getStatusBreakdown([])).toEqual([]);
  });

  it("groups real statuses and leaves approvals and severity out of the slices", () => {
    const slices = getStatusBreakdown([
      incident({ id: "1", status: "new" }),
      incident({ id: "2", status: "awaiting_approval" }),
      incident({ id: "3", status: "resolved" }),
      incident({ id: "4", status: "failed" }),
    ]);
    expect(slices.map((slice) => slice.label)).toEqual(["New", "Waiting for approval", "Resolved", "Failed"]);
    expect(slices.every((slice) => slice.id !== "critical")).toBe(true);
  });
});

describe("filterIncidents", () => {
  const rows = [
    incident({ id: "1", status: "new" }),
    incident({ id: "2", status: "awaiting_approval" }),
    incident({ id: "3", status: "resolved" }),
  ];

  it("keeps open and approval rows separate", () => {
    expect(filterIncidents(rows, "approval").map((item) => item.id)).toEqual(["2"]);
    expect(filterIncidents(rows, "resolved").map((item) => item.id)).toEqual(["3"]);
    expect(filterIncidents(rows, "all")).toHaveLength(3);
  });
});

describe("quickStartSteps", () => {
  it("stays incomplete with no investigations", () => {
    expect(quickStartSteps([])).toEqual({ opened: false, investigated: false, finished: false });
  });

  it("marks the walkthrough from stored statuses only", () => {
    expect(
      quickStartSteps([
        incident({ id: "1", status: "new", scenario_key: "bad_deploy" }),
        incident({ id: "2", status: "resolved", scenario_key: null }),
      ]),
    ).toEqual({ opened: true, investigated: true, finished: true });
  });
});

describe("relativeAge", () => {
  it("describes a short wait without inventing a clock", () => {
    expect(relativeAge("2026-11-25T12:06:00.000Z", now)).toBe("4 min ago");
    expect(relativeAge("not-a-date", now)).toBe("");
  });
});
