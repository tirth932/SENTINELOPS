export type ChainEdge = {
  basis?: string;
  established?: boolean;
  missing?: string[];
} | null;

export function chainLabel(edge: ChainEdge): string {
  if (!edge) return "";
  const basis = edge.basis === "observed" ? "Observed together" : "Inferred from order";
  const certainty = edge.established ? "Established" : "Not established";
  const missing = edge.missing?.length ? ` Missing: ${edge.missing.join("; ")}` : "";
  return `${basis}. ${certainty}.${missing}`;
}

export function supportLabel(value?: string): string {
  if (!value) return "";
  return value.replaceAll("_", " ");
}

export function findingStatusLabel(verification?: string, classification?: string): string {
  if (verification === "verified") return "Verified";
  if (verification === "supported_inference") return "Supported inference";
  if (verification === "hypothesis") return "Hypothesis";
  if (verification === "insufficient_evidence") return "Insufficient evidence";
  if (verification === "rejected") return "Rejected";
  if (!verification && !classification) return "";
  return "Unverified legacy finding";
}

export type EvidenceDelta = {
  available?: boolean;
  reason?: string;
  new_ids?: string[];
  missing_ids?: string[];
  leading_category_changed?: boolean;
  previous_category?: string | null;
  current_category?: string | null;
  previous_support_label?: string;
  current_support_label?: string;
} | null;

export type ProcessingSummary = {
  source_lines?: number;
  lines_examined?: number;
  lines_not_examined?: number;
  processing_status?: string;
} | null;

export type SelectionSummary = {
  examined?: number;
  stored?: number;
  omitted?: number;
  duplicate_copies_omitted?: number;
  reasons?: string[];
} | null;

export type InvestigationFingerprint = {
  value?: string;
  rules_version?: string;
} | null;

export function evidenceDeltaText(delta?: EvidenceDelta): string {
  if (!delta) return "";
  if (delta.available === false) {
    return delta.reason || "The previous report has no fingerprint, so the runs cannot be compared.";
  }
  const added = delta.new_ids?.length ?? 0;
  const removed = delta.missing_ids?.length ?? 0;
  const labelChanged = Boolean(
    delta.previous_support_label &&
      delta.current_support_label &&
      delta.previous_support_label !== delta.current_support_label,
  );
  if (!delta.leading_category_changed && added === 0 && removed === 0 && !labelChanged) return "";
  const parts: string[] = [];
  if (delta.leading_category_changed) {
    const previous = (delta.previous_category || "none").replaceAll("_", " ");
    const current = (delta.current_category || "none").replaceAll("_", " ");
    parts.push(`Leading category changed from ${previous} to ${current}.`);
  }
  if (added || removed) parts.push(`${added} new evidence id(s), ${removed} missing.`);
  if (labelChanged) {
    parts.push(
      `Support changed from ${delta.previous_support_label?.replaceAll("_", " ")} to ${delta.current_support_label?.replaceAll("_", " ")}.`,
    );
  }
  return parts.join(" ");
}

export function selectionText(selection?: SelectionSummary): string {
  if (!selection || selection.examined == null || selection.stored == null) return "";
  const reasons = selection.reasons?.length ? selection.reasons.join(", ") : "none";
  return `Examined ${selection.examined} significant lines, stored ${selection.stored}, omitted ${selection.omitted ?? 0}. Duplicate copies omitted: ${selection.duplicate_copies_omitted ?? 0}. Reasons: ${reasons}.`;
}

export function fingerprintText(fingerprint?: InvestigationFingerprint): string {
  if (!fingerprint?.value) return "";
  return `Rules ${fingerprint.rules_version || "unrecorded"}. Fingerprint ${fingerprint.value.slice(0, 12)}.`;
}

export function statusTextRepeatsPill(pill: string, outcome: string): boolean {
  return pill.trim().toLowerCase() === outcome.trim().toLowerCase();
}

export function hideBusyRefreshError(hasData: boolean, httpStatus: number | undefined, runStatus?: string | null): boolean {
  if (!hasData) return false;
  if (httpStatus !== 503 && httpStatus !== 0) return false;
  return runStatus === "queued" || runStatus === "running" || runStatus === "investigating" || runStatus === "awaiting_approval" || runStatus === "awaiting_input";
}

export function runOutcomeLabel(status?: string | null, reportStatus?: string | null): string {
  if (reportStatus === "historical") {
    return "Historical report. The latest run did not replace it.";
  }
  switch (status) {
    case null:
    case undefined:
    case "":
    case "new":
      return "Not started";
    case "queued":
      return "Queued";
    case "running":
    case "investigating":
      return "Running";
    case "partially_completed":
      return "Partially completed";
    case "failed":
      return "Failed";
    case "cancelled":
      return "Cancelled";
    case "completed":
    case "resolved":
      return "Completed";
    default:
      return status.replaceAll("_", " ");
  }
}

export function attachmentStatusLabel(status?: string | null): string {
  switch (status) {
    case "uploaded":
      return "Received";
    case "processing":
      return "Extracting";
    case "ready":
      return "Ready";
    case "failed":
      return "Failed";
    default:
      return status ? status.replaceAll("_", " ") : "Unknown";
  }
}

export function fileCountText(attachments: { status?: string }[] | undefined): string {
  const rows = attachments ?? [];
  const ready = rows.filter((item) => item.status === "ready").length;
  const failed = rows.filter((item) => item.status === "failed").length;
  const waiting = rows.filter((item) => item.status === "uploaded" || item.status === "processing").length;
  return `${rows.length} received, ${ready} processed, ${failed} failed${waiting ? `, ${waiting} still extracting` : ""}.`;
}

export function processingText(processing?: ProcessingSummary): string {
  const unseen = processing?.lines_not_examined ?? 0;
  if (!processing || unseen <= 0) return "";
  return `Partial coverage. Examined ${processing.lines_examined ?? 0} of ${processing.source_lines ?? 0} lines. ${unseen} lines were not examined.`;
}
