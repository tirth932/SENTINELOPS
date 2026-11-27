import { type StageId, eventCopy, humanize, stageLabels } from "@/lib/copy";

export type FlowEvent = {
  seq?: number;
  kind: string;
  message?: string;
  payload?: Record<string, unknown>;
  created_at?: string;
};

export type StageState = "pending" | "active" | "done" | "skipped" | "failed" | "waiting";

export type FlowStage = {
  id: StageId;
  label: string;
  state: StageState;
};

export type SpecialistLane = {
  id: string;
  label: string;
  state: "not_selected" | "working" | "finished" | "failed";
  finding: string;
};

export type FlowSnapshot = {
  stages: FlowStage[];
  now: string;
  next: string;
  round: number;
  verifierDecision: string | null;
  specialists: SpecialistLane[];
  recovered: boolean | null;
  finished: boolean;
  approvalWaiting: boolean;
};

const order: StageId[] = stageLabels.map((item) => item.id);

const readers = new Set([
  "log_analyst",
  "metrics_analyst",
  "trace_analyst",
  "deployment_investigator",
  "vision_analyst",
  "document_analyst",
  "knowledge_analyst",
  "infrastructure_analyst",
  "database_analyst",
  "security_analyst",
]);

const laneOrder = [
  { id: "log_analyst", label: "Logs" },
  { id: "metrics_analyst", label: "Metrics" },
  { id: "trace_analyst", label: "Traces" },
  { id: "deployment_investigator", label: "Deployments" },
  { id: "database_analyst", label: "Database" },
  { id: "infrastructure_analyst", label: "Infrastructure" },
  { id: "security_analyst", label: "Security" },
] as const;

function agentOf(event: FlowEvent): string {
  return String(event.payload?.agent ?? "");
}

function stageFor(event: FlowEvent): StageId | null {
  const agent = agentOf(event);
  switch (event.kind) {
    case "opened":
    case "received":
    case "upload":
    case "extraction_ready":
      return "received";
    case "halted":
    case "follow_up":
      return "specialists";
    case "planned":
      return agent === "remediation_planner" ? "plan" : "specialists";
    case "tool_failed":
    case "partial":
      return "evidence";
    case "completed":
      return readers.has(agent) ? "evidence" : "report";
    case "correlated":
      return "hypotheses";
    case "verified":
    case "configuration_required":
      return "verify";
    case "no_action":
      return "plan";
    case "awaiting_approval":
    case "approval":
      return "approval";
    case "executed":
    case "execute_failed":
    case "skipped":
      return "execute";
    case "verified_recovery":
      return "recovery";
    case "reported":
    case "memory":
      return "report";
    default:
      return null;
  }
}

function decisionOf(event: FlowEvent): string | null {
  const payload = event.payload?.decision;
  if (typeof payload === "string") return payload;
  const message = event.message ?? "";
  const match = message.match(/decision:\s*([a-z_]+)/i);
  return match?.[1] ?? null;
}

export function deriveFlowState(events: FlowEvent[], runStatus: string | null | undefined): FlowSnapshot {
  const sorted = [...events].sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0));
  const reached = new Map<StageId, StageState>();
  const findings = new Map<string, string>();
  const chosen = new Set<string>();
  let verifierDecision: string | null = null;
  let round = 0;
  let recovered: boolean | null = null;
  let approvalChoice: string | null = null;

  for (const event of sorted) {
    if (event.kind === "planned" && agentOf(event) === "supervisor") {
      const agents = event.payload?.agents;
      if (Array.isArray(agents)) {
        agents.forEach((item) => chosen.add(String(item)));
      }
    }
    if (readers.has(agentOf(event)) && event.message) {
      findings.set(agentOf(event), event.message);
      if (event.kind === "tool_failed") findings.set(agentOf(event), event.message);
    }
    if (event.kind === "verified") {
      round += 1;
      verifierDecision = decisionOf(event);
    }
    if (event.kind === "approval") {
      approvalChoice = decisionOf(event);
    }
    if (event.kind === "verified_recovery") {
      recovered = event.payload?.recovered === true ? true : event.payload?.recovered === false ? false : null;
    }
    if (event.kind === "configuration_required") {
      reached.set("verify", "failed");
      continue;
    }
    if (event.kind === "failed") {
      const last = [...reached.keys()].at(-1) ?? "evidence";
      reached.set(last, "failed");
      continue;
    }
    const stage = stageFor(event);
    if (!stage) continue;
    if (event.kind === "execute_failed" || (event.kind === "verified_recovery" && recovered === false)) {
      reached.set(stage, "failed");
      continue;
    }
    if (event.kind === "no_action" || event.kind === "skipped") {
      reached.set(stage, "skipped");
      continue;
    }
    reached.set(stage, "done");
  }

  const approvalWaiting = runStatus === "awaiting_approval";
  const running = runStatus === "running" || runStatus === "queued" || runStatus === "investigating";
  const finished = runStatus === "completed" || runStatus === "resolved" || runStatus === "failed" || runStatus === "escalated";

  if (approvalWaiting) reached.set("approval", "waiting");

  const touched = [...reached.keys()].map((id) => order.indexOf(id)).filter((index) => index >= 0);
  const max = touched.length ? Math.max(...touched) : -1;
  let blocked = false;
  for (let index = 0; index < order.length; index += 1) {
    const id = order[index];
    const state = reached.get(id);
    if (state === "skipped" || state === "failed") {
      blocked = true;
      continue;
    }
    if (!state && index < max) reached.set(id, blocked ? "skipped" : "done");
  }

  let active: StageId | null = null;
  if (runStatus === "queued") active = "received";
  else if (runStatus === "awaiting_input") active = "specialists";
  else if (approvalWaiting) active = "approval";
  else if (running) active = order[Math.min(order.length - 1, max + 1)] ?? "received";

  if (finished) {
    for (let index = max + 1; index < order.length; index += 1) {
      const id = order[index];
      if (!reached.has(id)) reached.set(id, "skipped");
    }
    active = null;
  }

  const stages: FlowStage[] = stageLabels.map((item) => {
    let state = reached.get(item.id) ?? "pending";
    if (active === item.id && state !== "waiting" && state !== "failed") state = "active";
    return { id: item.id, label: item.label, state };
  });

  const specialists: SpecialistLane[] = laneOrder.map((lane) => {
    const selected = chosen.size === 0 || chosen.has(lane.id);
    const finding = findings.get(lane.id) ?? "";
    let state: SpecialistLane["state"] = "not_selected";
    if (chosen.size > 0 && !chosen.has(lane.id)) state = "not_selected";
    else if (finding && finding.toLowerCase().includes("fail")) state = "failed";
    else if (finding) state = "finished";
    else if (selected && (running || approvalWaiting)) state = chosen.size === 0 && !running ? "not_selected" : "working";
    else if (selected && finished && !finding) state = "not_selected";
    const account = findings.get("document_analyst") ?? "";
    const text =
      finding ||
      (state === "not_selected" && account
        ? "Your written account was used. No separate file of this kind was attached."
        : "");
    return { id: lane.id, label: lane.label, state, finding: text };
  });

  const latest = sorted.at(-1);
  const now = nowSentence({
    runStatus,
    latest,
    verifierDecision,
    round,
    recovered,
    approvalChoice,
    approvalWaiting,
  });
  const next = nextSentence({ runStatus, verifierDecision, approvalWaiting, recovered, finished });

  return {
    stages,
    now,
    next,
    round: Math.min(round, 2),
    verifierDecision,
    specialists,
    recovered,
    finished,
    approvalWaiting,
  };
}

function nowSentence(input: {
  runStatus: string | null | undefined;
  latest: FlowEvent | undefined;
  verifierDecision: string | null;
  round: number;
  recovered: boolean | null;
  approvalChoice: string | null;
  approvalWaiting: boolean;
}): string {
  if (input.runStatus === "awaiting_configuration") {
    return "This is a real investigation, and no model is configured. No logs or metrics were invented.";
  }
  if (!input.runStatus) return "Investigation has not started yet. Click Investigate to begin.";
  if (input.runStatus === "queued") return "The investigation is queued. A worker will pick it up.";
  if (input.approvalWaiting) return "A fix is ready for you. Nothing changes until you approve it.";
  if (input.runStatus === "awaiting_input") return "The investigation needs a short answer before it can continue.";
  if (input.verifierDecision === "needs_more") {
    return `The verifier wants another look. This is round ${Math.min(input.round, 2)} of 2.`;
  }
    if (input.verifierDecision === "insufficient") return "The verifier stopped. There is not enough evidence for one cause.";
    if (input.verifierDecision === "plausible") return "The account you wrote was used as the evidence. The finding is in the summary.";
  if (input.recovered === true) return "Recovered. Health was read again and the service looks healthy.";
  if (input.recovered === false) return "Not recovered. The action did not fix the problem. Health was checked separately.";
  if (input.approvalChoice === "reject") return "You rejected the fix. It was not applied.";
  if (input.approvalChoice === "request_changes") return "You asked for changes. Nothing was applied.";
  if (input.latest) {
    const known = eventCopy[input.latest.kind];
    if (known) return known.sentence;
    return humanize(input.latest.kind);
  }
  if (input.runStatus === "running" || input.runStatus === "investigating") return "Specialists are reading the telemetry.";
  return "The run is idle.";
}

function nextSentence(input: {
  runStatus: string | null | undefined;
  verifierDecision: string | null;
  approvalWaiting: boolean;
  recovered: boolean | null;
  finished: boolean;
}): string {
  if (input.runStatus === "awaiting_configuration") {
    return "Use a sandbox example for a full simulated run, or configure a narrator on the server.";
  }
  if (!input.runStatus) return "Start the investigation when you are ready.";
  if (input.runStatus === "queued" || input.runStatus === "running" || input.runStatus === "investigating") {
    return "You can watch. The next pause is your approval, if a fix is proposed.";
  }
  if (input.approvalWaiting) return "Review the fix, then approve, request changes, or reject it.";
  if (input.runStatus === "awaiting_input") return "Answer the question in Follow-up.";
  if (input.recovered === true) return "Recovered. You can still ask a follow-up.";
  if (input.recovered === false) return "Not recovered. You can still ask a follow-up.";
  if (input.verifierDecision === "insufficient" || input.verifierDecision === "multiple" || input.verifierDecision === "rejected") {
    return "No fix should be applied. Read the report.";
  }
  if (input.verifierDecision === "plausible") {
    return "No production change was made. A log, metric, or deployment file would confirm the reading.";
  }
  if (input.finished) return "The run is finished. You can still ask a follow-up.";
  return "Wait for the next step.";
}

export type AlertDraft = {
  id: string;
  title: string;
  body: string;
  tone: "success" | "info" | "warning" | "error" | "attention";
  href?: string;
};

const alertKinds = new Set([
  "planned",
  "verified",
  "awaiting_approval",
  "executed",
  "execute_failed",
  "verified_recovery",
  "reported",
  "memory",
  "failed",
]);

export function alertsForEvents(
  events: FlowEvent[],
  seen: string[],
  incidentId: string,
): { alerts: AlertDraft[]; seen: string[] } {
  const known = new Set(seen);
  const alerts: AlertDraft[] = [];
  for (const event of events) {
    const id = `${incidentId}:${event.seq ?? event.kind}:${event.message ?? ""}`;
    if (known.has(id) || !alertKinds.has(event.kind)) continue;
    if (event.kind === "planned" && agentOf(event) !== "supervisor" && agentOf(event) !== "remediation_planner") continue;
    if (event.kind === "verified" && decisionOf(event) !== "needs_more" && decisionOf(event) !== "insufficient") continue;
    known.add(id);
    const copy = eventCopy[event.kind] ?? { title: humanize(event.kind), sentence: "The run recorded a step.", tone: "info" as const };
    const tone =
      event.kind === "awaiting_approval"
        ? "attention"
        : event.kind === "failed" || event.kind === "execute_failed" || (event.kind === "verified_recovery" && event.payload?.recovered === false)
          ? "error"
          : event.kind === "verified_recovery" || event.kind === "reported"
            ? "success"
            : "info";
    alerts.push({
      id,
      title: copy.title,
      body: copy.sentence,
      tone,
      href: `/incidents/${incidentId}${event.kind === "awaiting_approval" ? "?tab=remediation" : ""}`,
    });
  }
  return { alerts, seen: [...known] };
}
