import { describe, expect, it } from "vitest";
import { contentHash, dedupeEvidence, evidenceStats, groupByIncident, normalizeEvidence, parseJsonDoc } from "./normalize";

const log = "2026-04-12T10:00:12Z ERROR gateway timeout service=auth status=504 duration_ms=4200 threshold_ms=1000";

describe("normalizeEvidence", () => {
  it("parses a log line into a title, summary, and facts", () => {
    const item = normalizeEvidence({ id: "ev-3f2a1b00-0000-4000-8000-000000000001", incident_id: "inc-1", source_type: "log", content: log, verification_status: "unverified" });
    expect(item.kind).toBe("log");
    expect(item.shortId).toBe("EV-3F2A1B");
    expect(item.level).toBe("ERROR");
    expect(item.service).toBe("auth");
    expect(item.title).toContain("gateway");
    expect(item.title).toContain("auth");
    expect(item.summary).toContain("4200 ms");
    expect(item.facts[0]?.ratio).toBeCloseTo(4.2);
    expect(item.verified).toBe(false);
    expect(item.raw).not.toBe(item.title);
  });

  it("keeps quoted field values", () => {
    const item = normalizeEvidence({
      id: "ev-aaaaaa",
      source_type: "log",
      content: '2026-04-12T10:00:12Z WARN checkout pool_full service="checkout api" pool_used=10 pool_max=10',
    });
    expect(item.level).toBe("WARNING");
    expect(item.details.service).toBe("checkout api");
    expect(item.facts.some((fact) => fact.value === "10/10")).toBe(true);
  });

  it("reads a JSON report and survives invalid JSON", () => {
    const valid = normalizeEvidence({ id: "ev-bbbbbb", source_type: "report", content: '{"title":"Pool report","summary":"Connections were refused","kept":true}' });
    expect(valid.kind).toBe("report");
    expect(valid.title).toBe("Pool report");
    expect(valid.summary).toContain("Connections were refused");
    const invalid = normalizeEvidence({ id: "ev-cccccc", content: "{not json" });
    expect(parseJsonDoc("{not json")?.valid).toBe(false);
    expect(invalid.summary).toContain("could not be read");
  });

  it("treats a parsed-lines note as a note and clips long text", () => {
    const note = `Parsed checkout.log. 7 significant lines. No lines were invented. ${"x".repeat(200)}`;
    const item = normalizeEvidence({ id: "ev-dddddd", content: note });
    expect(item.kind).toBe("note");
    expect(item.title.endsWith("…")).toBe(true);
    expect(item.title.length).toBeLessThanOrEqual(80);
  });

  it("collapses repeats in one incident and counts other investigations", () => {
    const rows = [
      normalizeEvidence({ id: "ev-111111", incident_id: "a", content: log }),
      normalizeEvidence({ id: "ev-222222", incident_id: "a", content: log }),
      normalizeEvidence({ id: "ev-333333", incident_id: "b", content: log }),
    ];
    expect(contentHash(log)).toBe(contentHash(`  ${log}  `));
    const cards = dedupeEvidence(rows);
    expect(cards).toHaveLength(2);
    expect(cards.find((card) => card.incidentId === "a")?.count).toBe(2);
    expect(cards.every((card) => card.seenIn === 2)).toBe(true);
    const groups = groupByIncident(cards);
    expect(groups).toHaveLength(2);
    expect(evidenceStats(cards).total).toBe(3);
    expect(evidenceStats([]).total).toBe(0);
  });

  it("keeps a card when the incident id is missing", () => {
    const card = dedupeEvidence([normalizeEvidence({ id: "ev-eeeeee", content: "plain note" })])[0];
    expect(card?.incidentId).toBe("");
    expect(groupByIncident([card!])[0]?.incidentId).toBe("unknown");
  });
});
