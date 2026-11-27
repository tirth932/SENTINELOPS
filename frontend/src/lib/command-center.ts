import { lookupScenario, lookupStatus, stageLabels } from "@/lib/copy";
import type { IncidentBrief } from "@/lib/types";

/** Statuses the dashboard counts as still open. Matches the API. */
export const OPEN_STATUSES = new Set([
  "new",
  "queued",
  "running",
  "investigating",
  "root_cause_identified",
  "awaiting_approval",
  "awaiting_input",
  "remediating",
  "verifying_recovery",
  "escalated",
]);

const RUNNING = new Set(["queued", "running", "investigating", "remediating", "verifying_recovery"]);
const APPROVAL = new Set(["awaiting_approval", "awaiting_input"]);

export type AttentionKind = "approval" | "failed" | "critical" | "running";

export type AttentionItem = {
  key: string;
  kind: AttentionKind;
  incidentId: string;
  publicId: string;
  sentence: string;
  ageLabel: string;
  href: string;
  action: string;
};

export type StatusSlice = {
  id: string;
  label: string;
  value: number;
};

export type ListFilter = "all" | "open" | "approval" | "resolved";

const BUCKETS: { id: string; label: string; statuses: string[] }[] = [
  { id: "new", label: "New", statuses: ["new"] },
  {
    id: "investigating",
    label: "Investigating",
    statuses: ["investigating", "queued", "running", "root_cause_identified", "remediating", "verifying_recovery", "escalated"],
  },
  { id: "approval", label: "Waiting for approval", statuses: ["awaiting_approval", "awaiting_input"] },
  { id: "resolved", label: "Resolved", statuses: ["resolved", "completed"] },
  { id: "failed", label: "Failed", statuses: ["failed"] },
];

/** How far a status has moved through the 10-stage flow. Unknown statuses stay at the start. */
const STAGE_AT: Record<string, number> = {
  new: 0,
  queued: 1,
  running: 2,
  investigating: 2,
  root_cause_identified: 4,
  awaiting_approval: 6,
  awaiting_input: 6,
  remediating: 7,
  verifying_recovery: 8,
  resolved: 9,
  completed: 9,
  failed: 8,
  escalated: 5,
};

export function relativeAge(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "";
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return "";
  const minutes = Math.max(0, Math.round((now - then) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} hr ago`;
  return `${Math.round(hours / 24)} days ago`;
}

function ageLabel(iso: string, now: number) {
  const relative = relativeAge(iso, now);
  return relative ? `opened ${relative}` : "";
}

export function getAttentionItems(incidents: IncidentBrief[], pendingCount: number, now = Date.now()): AttentionItem[] {
  const items: AttentionItem[] = [];
  const seen = new Set<string>();
  const add = (item: AttentionItem) => {
    if (item.incidentId && seen.has(item.incidentId)) return;
    if (item.incidentId) seen.add(item.incidentId);
    items.push(item);
  };

  for (const incident of incidents) {
    if (!APPROVAL.has(incident.status)) continue;
    add({
      key: `approval-${incident.id}`,
      kind: "approval",
      incidentId: incident.id,
      publicId: incident.public_id,
      sentence: `${incident.title} is waiting for your approval`,
      ageLabel: ageLabel(incident.detected_at, now),
      href: `/incidents/${incident.id}`,
      action: "Review approval",
    });
  }

  const listedApprovals = items.length;
  if (pendingCount > listedApprovals) {
    items.unshift({
      key: "approval-rest",
      kind: "approval",
      incidentId: "",
      publicId: "",
      sentence: `${pendingCount} approvals are waiting`,
      ageLabel: "",
      href: "/incidents?status=awaiting_approval",
      action: "Review approval",
    });
  }

  for (const incident of incidents) {
    if (incident.status !== "failed") continue;
    add({
      key: `failed-${incident.id}`,
      kind: "failed",
      incidentId: incident.id,
      publicId: incident.public_id,
      sentence: `${incident.title} failed. The run or the fix did not succeed.`,
      ageLabel: ageLabel(incident.detected_at, now),
      href: `/incidents/${incident.id}`,
      action: "Open incident",
    });
  }

  for (const incident of incidents) {
    if (incident.severity !== "critical" || !OPEN_STATUSES.has(incident.status)) continue;
    add({
      key: `critical-${incident.id}`,
      kind: "critical",
      incidentId: incident.id,
      publicId: incident.public_id,
      sentence: `${incident.title} is still open and marked critical`,
      ageLabel: ageLabel(incident.detected_at, now),
      href: `/incidents/${incident.id}`,
      action: "Open incident",
    });
  }

  for (const incident of incidents) {
    if (!RUNNING.has(incident.status)) continue;
    add({
      key: `running-${incident.id}`,
      kind: "running",
      incidentId: incident.id,
      publicId: incident.public_id,
      sentence: `${incident.title} is ${lookupStatus(incident.status).label.toLowerCase()}`,
      ageLabel: ageLabel(incident.detected_at, now),
      href: `/incidents/${incident.id}`,
      action: "Watch live",
    });
  }

  return items;
}

export function getStatusBreakdown(incidents: IncidentBrief[]): StatusSlice[] {
  return BUCKETS.map((bucket) => ({
    id: bucket.id,
    label: bucket.label,
    value: incidents.filter((item) => bucket.statuses.includes(item.status)).length,
  })).filter((slice) => slice.value > 0);
}

export function filterIncidents(incidents: IncidentBrief[], filter: ListFilter): IncidentBrief[] {
  if (filter === "open") return incidents.filter((item) => OPEN_STATUSES.has(item.status));
  if (filter === "approval") return incidents.filter((item) => APPROVAL.has(item.status));
  if (filter === "resolved") return incidents.filter((item) => item.status === "resolved" || item.status === "completed");
  return incidents;
}

export function scenarioLabel(incident: IncidentBrief): string {
  return lookupScenario(incident.scenario_key)?.title ?? "";
}

export function stageProgress(status: string): { index: number; total: number; label: string } {
  const index = STAGE_AT[status] ?? 0;
  return { index, total: stageLabels.length, label: lookupStatus(status).meaning };
}

export function quickStartSteps(incidents: IncidentBrief[]): { opened: boolean; investigated: boolean; finished: boolean } {
  return {
    opened: incidents.some((item) => Boolean(item.scenario_key)),
    investigated: incidents.some((item) => item.status !== "new"),
    finished: incidents.some((item) => item.status === "resolved" || item.status === "completed"),
  };
}
