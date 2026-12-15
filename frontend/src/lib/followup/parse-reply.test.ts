import { describe, expect, it } from "vitest";
import { parseFollowUpReply } from "./parse-reply";
import { tokenizeSql } from "./sql";

const EV_LOG = "ev-11111111-2222-3333-4444-555555555555";
const EV_METRIC = "ev-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee";
const LOG = `2026-12-15T10:00:10Z ERROR slow_query duration_ms=4200 threshold_ms=1000 query_id=q1 db.statement=SELECT * FROM orders WHERE id = 1`;

const durations = `
This answer uses the stored investigation only.

Operator-provided context, unverified
Title: Checkout is slow

Source evidence
Only this section can establish a fact.
${EV_LOG} (log): ${LOG}
${EV_LOG} (log): ${LOG}
${EV_LOG} (log): ${LOG}
${EV_METRIC} (metric): 2026-12-15T10:00:12Z INFO pool_wait checkout_duration_ms=800

Verified findings
Recomputed from stored evidence. The saved summary was not used.
slow_query (verified): A statement ran longer than its threshold. Cited: ${EV_LOG}

Previous assistant statements from the saved report are conversation context, NOT evidence, and may be wrong.
The pool was exhausted.

Operator question: What are the exact execution durations?
`.trim();

const pool = `
Connection pool exhaustion is verified from the stored rows.
Cited evidence: ${EV_METRIC} (metric).
Previous assistant statements were not used as evidence.
`.trim();

const missingIndex = `
Confirmed: the stored evidence does not support an index recommendation.
Unknown: which index to create.
Missing evidence: the SQL statement, its WHERE or JOIN columns, EXPLAIN ANALYZE output, and index metadata.
Required to verify: those four artifacts for the same statement.
Previous assistant statements were not used as evidence.
`.trim();

const history = `
Previous conclusion (history): slow_query.
Test slow query against the next hypothesis before treating it as the cause.
Ranking changed: yes.
Cited evidence: ${EV_LOG} (log).
Required evidence: an explain plan for the same statement.
Inconclusive when: the measurement is missing.
`.trim();

describe("parseFollowUpReply", () => {
  it("parses the execution-duration bundle without repeating log lines", () => {
    const parsed = parseFollowUpReply(durations);
    expect(parsed.trustBadge).toBe(true);
    expect(parsed.shortAnswer).toBe("A statement ran longer than its threshold.");
    expect(parsed.logLines).toHaveLength(2);
    expect(parsed.logLines[0].count).toBe(3);
    expect(parsed.logLines[0].fields.duration_ms).toBe("4200");
    expect(parsed.sqlBlocks[0]).toContain("SELECT * FROM orders");
    expect(parsed.evidenceRefs.map((item) => item.n)).toEqual([1, 2]);
    expect(parsed.evidenceRefs[0]).toMatchObject({ id: EV_LOG, kind: "log" });
    expect(parsed.sections.map((item) => item.title)).toEqual([
      "Your notes (unverified)",
      "Earlier statements (not evidence)",
      "Full evidence lines",
    ]);
    expect(parsed.rawText).toContain("Operator question:");
    expect(parsed.sections.map((item) => item.body).join("\n")).not.toContain("Operator question:");
  });

  it("parses a verified pool reply", () => {
    const parsed = parseFollowUpReply(pool);
    expect(parsed.trustBadge).toBe(true);
    expect(parsed.shortAnswer).toMatch(/Connection pool exhaustion is verified/);
    expect(parsed.evidenceRefs[0].kind).toBe("metric");
    expect(parsed.keyPoints.some((item) => item.tone === "verified")).toBe(true);
  });

  it("parses a missing-index reply into missing evidence", () => {
    const parsed = parseFollowUpReply(missingIndex);
    expect(parsed.shortAnswer).toMatch(/does not support an index recommendation/);
    expect(parsed.missingEvidence.join(" ")).toMatch(/SQL statement/);
    expect(parsed.missingEvidence.join(" ")).toMatch(/four artifacts/);
    expect(parsed.unverified.join(" ")).toMatch(/which index to create/);
    expect(parsed.keyPoints.some((item) => item.tone === "missing")).toBe(true);
  });

  it("parses a previous-conclusion reply", () => {
    const parsed = parseFollowUpReply(history);
    expect(parsed.conclusion?.previous).toBe("slow_query");
    expect(parsed.conclusion?.rankingChanged).toBe("yes");
    expect(parsed.conclusion?.requiredEvidence).toMatch(/explain plan/);
    expect(parsed.conclusion?.inconclusiveWhen).toMatch(/measurement is missing/);
    expect(parsed.shortAnswer).toMatch(/Test slow query against the next hypothesis/);
    expect(parsed.evidenceRefs).toHaveLength(1);
  });

  it("returns an empty parse for an empty reply", () => {
    const parsed = parseFollowUpReply("  \n");
    expect(parsed.shortAnswer).toBeNull();
    expect(parsed.keyPoints).toEqual([]);
    expect(parsed.evidenceRefs).toEqual([]);
  });

  it("uses the first sentences when a reply has no markers", () => {
    const parsed = parseFollowUpReply("Checkout slowed after the last release. The stored rows do not name a single cause.");
    expect(parsed.shortAnswer).toBe("Checkout slowed after the last release. The stored rows do not name a single cause.");
    expect(parsed.trustBadge).toBe(false);
  });

  it("keeps evidence ids when a reply is only ids", () => {
    const parsed = parseFollowUpReply(`${EV_LOG} (log)\n${EV_LOG} (trace)`);
    expect(parsed.shortAnswer).toBeNull();
    expect(parsed.evidenceRefs).toEqual([expect.objectContaining({ id: EV_LOG, n: 1, kind: "log" })]);
  });

  it("merges grounding fields without inventing a sentence", () => {
    const parsed = parseFollowUpReply("No stored evidence matched that question. Nothing was invented.", {
      missing: ["the SQL statement"],
      verified_categories: ["slow_query"],
    });
    expect(parsed.missingEvidence).toContain("the SQL statement");
    expect(parsed.verified).toContain("slow query");
  });
});

describe("tokenizeSql", () => {
  it("keeps asterisks as plain text and uppercases keywords", () => {
    const tokens = tokenizeSql("SELECT * FROM orders WHERE id = 1");
    expect(tokens.map((item) => item.text).join("")).toBe("SELECT * FROM orders WHERE id = 1");
    expect(tokens.find((item) => item.text === "*")?.type).toBe("plain");
    expect(tokens.filter((item) => item.type === "keyword").map((item) => item.text)).toEqual(["SELECT", "FROM", "WHERE"]);
  });
});
