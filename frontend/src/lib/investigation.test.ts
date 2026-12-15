import { describe, expect, it } from "vitest";
import { attachmentStatusLabel, chainLabel, evidenceDeltaText, fileCountText, findingStatusLabel, fingerprintText, hideBusyRefreshError, processingText, runOutcomeLabel, selectionText, statusTextRepeatsPill, supportLabel } from "./investigation";

describe("runOutcomeLabel", () => {
  it("distinguishes a run that has not finished from a historical report", () => {
    expect(runOutcomeLabel(null, "none")).toBe("Not started");
    expect(runOutcomeLabel("queued")).toBe("Queued");
    expect(runOutcomeLabel("running")).toBe("Running");
    expect(runOutcomeLabel("partially_completed")).toBe("Partially completed");
    expect(runOutcomeLabel("failed")).toBe("Failed");
    expect(runOutcomeLabel("cancelled")).toBe("Cancelled");
    expect(runOutcomeLabel("completed")).toBe("Completed");
    expect(runOutcomeLabel("failed", "historical")).toBe("Historical report. The latest run did not replace it.");
  });

  it("does not repeat the status pill and hides a busy refresh timeout", () => {
    expect(statusTextRepeatsPill("Running", "Running")).toBe(true);
    expect(statusTextRepeatsPill("Failed", "Historical report. The latest run did not replace it.")).toBe(false);
    expect(hideBusyRefreshError(true, 503, "running")).toBe(true);
    expect(hideBusyRefreshError(true, 0, "queued")).toBe(true);
    expect(hideBusyRefreshError(true, 503, "completed")).toBe(false);
    expect(hideBusyRefreshError(true, 500, "running")).toBe(false);
    expect(hideBusyRefreshError(false, 503, "running")).toBe(false);
  });
});

describe("chainLabel", () => {
  it("stays blank when there is no edge", () => {
    expect(chainLabel(null)).toBe("");
  });

  it("says an ordered edge is not established", () => {
    expect(chainLabel({ basis: "inferred", established: false, missing: ["retry telemetry"] })).toBe(
      "Inferred from order. Not established. Missing: retry telemetry",
    );
  });
});

describe("supportLabel", () => {
  it("reads the stored label in words", () => {
    expect(supportLabel("")).toBe("");
    expect(supportLabel("strongly_supported")).toBe("strongly supported");
  });
});

describe("findingStatusLabel", () => {
  it("separates confirmed findings from hypotheses and missing evidence", () => {
    expect(findingStatusLabel("verified", "observed")).toBe("Verified");
    expect(findingStatusLabel("supported_inference", "inference")).toBe("Supported inference");
    expect(findingStatusLabel("hypothesis", "hypothesis")).toBe("Hypothesis");
    expect(findingStatusLabel("insufficient_evidence", "observed")).toBe("Insufficient evidence");
    expect(findingStatusLabel("rejected", "observed")).toBe("Rejected");
    expect(findingStatusLabel(undefined, "observed")).toBe("Unverified legacy finding");
    expect(findingStatusLabel(undefined, "derived")).toBe("Unverified legacy finding");
    expect(findingStatusLabel()).toBe("");
  });
});

describe("evidence history text", () => {
  it("stays blank when nothing changed", () => {
    expect(evidenceDeltaText(null)).toBe("");
    expect(
      evidenceDeltaText({
        new_ids: [],
        missing_ids: [],
        leading_category_changed: false,
        previous_support_label: "strongly_supported",
        current_support_label: "strongly_supported",
      }),
    ).toBe("");
    expect(selectionText(null)).toBe("");
    expect(fingerprintText(null)).toBe("");
  });

  it("names a changed leading category", () => {
    expect(
      evidenceDeltaText({
        leading_category_changed: true,
        previous_category: "redis_connection_failure",
        current_category: "disk_exhaustion",
        new_ids: ["ev-2"],
        missing_ids: [],
      }),
    ).toBe("Leading category changed from redis connection failure to disk exhaustion. 1 new evidence id(s), 0 missing.");
  });

  it("reads selection counts when they were stored", () => {
    expect(
      selectionText({ examined: 20, stored: 4, omitted: 16, duplicate_copies_omitted: 12, reasons: ["ends", "first_of_kind"] }),
    ).toContain("Examined 20");
    expect(fingerprintText({ value: "abcdef1234567890", rules_version: "evidence-6" })).toBe(
      "Rules evidence-6. Fingerprint abcdef123456.",
    );
  });

  it("says when an older report cannot be compared", () => {
    expect(evidenceDeltaText({ available: false, reason: "The previous report has no fingerprint, so the runs cannot be compared." })).toBe(
      "The previous report has no fingerprint, so the runs cannot be compared.",
    );
    expect(processingText(null)).toBe("");
    expect(processingText({ lines_not_examined: 0, processing_status: "complete" })).toBe("");
    expect(processingText({ source_lines: 100001, lines_examined: 100000, lines_not_examined: 1 })).toContain("1 lines were not examined");
    expect(attachmentStatusLabel("processing")).toBe("Extracting");
    expect(fileCountText([{ status: "ready" }, { status: "failed" }, { status: "uploaded" }])).toBe(
      "3 received, 1 processed, 1 failed, 1 still extracting.",
    );
  });
});
