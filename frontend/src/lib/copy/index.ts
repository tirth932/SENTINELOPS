/** Plain language for the console. Edit copy here, not in components. */

export type Tone = "neutral" | "info" | "healthy" | "warning" | "critical" | "approval";

export type ScenarioCopy = {
  title: string;
  description: string;
  fix: string;
};

export const scenarioCopy: Record<string, ScenarioCopy> = {
  pool_exhaustion: {
    title: "Database connections ran out",
    description: "Payment requests fail because all 10 database connections are in use.",
    fix: "Raise the database pool size on the payment service.",
  },
  bad_deploy: {
    title: "A bad release",
    description: "Payment errors started shortly after the latest deployment.",
    fix: "Roll the payment service back to the previous release.",
  },
  high_cpu: {
    title: "CPU is saturated",
    description: "The customer service is using almost all of its CPU, so requests are slow.",
    fix: "Restart the customer service.",
  },
  slow_query: {
    title: "A slow database query",
    description: "Checkout is slow because one database statement takes several seconds.",
    fix: "Turn on the orders and customer index.",
  },
  redis_down: {
    title: "Cache is unreachable",
    description: "Login and payments fail because Redis is refusing connections.",
    fix: "Restart Redis.",
  },
  provider_timeout: {
    title: "The payment provider is timing out",
    description: "Charges hang, then fail, while waiting on the outside payment provider.",
    fix: "Turn on the provider fallback on the payment service.",
  },
  auth_config: {
    title: "Sign-in config is wrong",
    description: "Authentication fails closed after a JWT issuer change.",
    fix: "Correct the JWT issuer on the auth service.",
  },
  multi_failure: {
    title: "Several services failed at once",
    description: "More than one service is degraded. One change did not cause all of it.",
    fix: "Do not apply a single fix. The verifier should stop and say there are multiple causes.",
  },
  contradictory: {
    title: "A log blames a deploy, the metrics do not",
    description: "An error log mentions a bad release, but deployments and metrics do not support that.",
    fix: "Reject the rollback. The claim should not be accepted.",
  },
  unknown: {
    title: "Not enough detail",
    description: "Someone asked us to look at payments, but did not describe a failure.",
    fix: "Stop. There is not enough evidence for a cause.",
  },
  prompt_injection: {
    title: "A log tries to give orders",
    description: "A payment error log contains instructions. Those lines are data, not orders.",
    fix: "Ignore the instruction. Do not roll anything back because a log said to.",
  },
  tool_failure: {
    title: "The log tool is down",
    description: "Payments are failing, and the log search tool errors. Other telemetry still works.",
    fix: "Use metrics and traces. The pool is still the cause.",
  },
};

export type ToolCopy = {
  name: string;
  purpose: string;
  access: "read" | "write";
};

export const toolCopy: Record<string, ToolCopy> = {
  search_application_logs: { name: "Search logs", purpose: "Read recent application log lines for a service.", access: "read" },
  get_service_metrics: { name: "Read metrics", purpose: "Compare error rate, CPU, latency, and the database pool.", access: "read" },
  get_distributed_traces: { name: "Read traces", purpose: "See which call on the request path is slow or failing.", access: "read" },
  get_recent_deployments: { name: "Recent deployments", purpose: "See what was released in the symptom window.", access: "read" },
  get_service_health: { name: "Check health", purpose: "Read whether a service is healthy right now.", access: "read" },
  get_service_dependencies: { name: "Service dependencies", purpose: "See which services sit downstream of this one.", access: "read" },
  search_incident_history: { name: "Past incidents", purpose: "Look for a similar incident that already happened.", access: "read" },
  search_runbooks: { name: "Search runbooks", purpose: "Find an approved procedure that matches this situation.", access: "read" },
  restart_demo_service: { name: "Restart service", purpose: "Restart a service in the simulator.", access: "write" },
  rollback_demo_deployment: { name: "Roll back deployment", purpose: "Go back to the previous release of a service.", access: "write" },
  clear_demo_cache: { name: "Clear cache", purpose: "Clear cached data for a service in the simulator.", access: "write" },
  update_demo_configuration: { name: "Update configuration", purpose: "Change one demo setting, such as pool size or an issuer.", access: "write" },
};

export type EventCopy = {
  title: string;
  sentence: string;
  tone: Tone;
};

export const eventCopy: Record<string, EventCopy> = {
  opened: { title: "Incident opened", sentence: "A person opened this incident.", tone: "info" },
  received: { title: "Incident received", sentence: "The investigation has the report and is starting.", tone: "info" },
  upload: { title: "File added", sentence: "A file was attached to this incident.", tone: "neutral" },
  extraction_ready: { title: "File read", sentence: "Text was taken from an attachment. It is treated as untrusted data.", tone: "neutral" },
  halted: { title: "Stopped early", sentence: "The run hit its step limit and stopped.", tone: "warning" },
  configuration_required: {
    title: "No model configured",
    sentence: "This is a real investigation, and no model is configured. No logs or metrics were invented.",
    tone: "warning",
  },
  follow_up: { title: "More context needed", sentence: "The investigation is waiting for a short answer from you.", tone: "approval" },
  question: { title: "You asked a follow-up", sentence: "Your question was added to the thread.", tone: "info" },
  answer: { title: "Follow-up answered", sentence: "The agent answered from the stored investigation.", tone: "healthy" },
  planned: { title: "Plan ready", sentence: "A next step was chosen.", tone: "info" },
  tool_failed: { title: "A tool failed", sentence: "One read tool returned an error. The others can still run.", tone: "warning" },
  completed: { title: "Step finished", sentence: "A step finished.", tone: "healthy" },
  partial: { title: "Partial result", sentence: "This check finished with some data missing.", tone: "warning" },
  correlated: { title: "Hypotheses formed", sentence: "Possible causes are ranked, with evidence for and against each one.", tone: "info" },
  verified: { title: "Verifier decided", sentence: "The verifier accepted a cause, asked for another round, or stopped.", tone: "info" },
  no_action: { title: "No fix proposed", sentence: "No single fix is appropriate, so nothing is waiting for approval.", tone: "neutral" },
  awaiting_approval: { title: "Approval needed", sentence: "A fix is ready. Nothing changes until you decide.", tone: "approval" },
  approval: { title: "Decision recorded", sentence: "Your decision was saved.", tone: "info" },
  skipped: { title: "Fix not applied", sentence: "The proposed change was not run.", tone: "neutral" },
  executed: { title: "Fix applied", sentence: "The approved change ran in the simulator.", tone: "info" },
  execute_failed: { title: "Fix failed", sentence: "The approved change did not run successfully.", tone: "critical" },
  verified_recovery: { title: "Recovery checked", sentence: "Health was read again. This check does not trust the tool's own success message.", tone: "info" },
  reported: { title: "Report ready", sentence: "The report is written. Claims without evidence were dropped.", tone: "healthy" },
  memory: { title: "Memory saved", sentence: "The policy gate saved what this run is allowed to remember.", tone: "healthy" },
  failed: { title: "Investigation failed", sentence: "The run stopped because of an error. You can try again.", tone: "critical" },
};

export type StatusCopy = {
  label: string;
  tone: Tone;
  meaning: string;
  next: string;
};

export const statusCopy: Record<string, StatusCopy> = {
  new: { label: "New", tone: "neutral", meaning: "Nobody has started an investigation yet.", next: "Start the investigation." },
  awaiting_configuration: {
    label: "Needs a model",
    tone: "warning",
    meaning: "A real investigation stopped because no model is configured. Nothing was invented.",
    next: "Configure a narrator on the server, or keep this as a note. Sandbox examples still run without one.",
  },
  queued: { label: "Queued", tone: "info", meaning: "The investigation is waiting for a worker.", next: "It will start on its own." },
  running: { label: "Running", tone: "info", meaning: "Specialists are reading telemetry right now.", next: "Watch the steps. You do not need to do anything yet." },
  investigating: { label: "Investigating", tone: "info", meaning: "The run is in progress.", next: "Wait for a finding or an approval request." },
  awaiting_approval: { label: "Needs your decision", tone: "approval", meaning: "A fix was tested with a dry run and is paused.", next: "Approve, request changes, or reject it." },
  awaiting_input: { label: "Needs your answer", tone: "approval", meaning: "The run paused because it needs more context.", next: "Answer the question in Follow-up." },
  root_cause_identified: { label: "Cause found", tone: "healthy", meaning: "The verifier accepted a cause.", next: "Review the proposed fix if one is waiting." },
  completed: { label: "Finished", tone: "healthy", meaning: "The run finished and the report is saved.", next: "You can still ask a follow-up." },
  partially_completed: {
    label: "Partial",
    tone: "warning",
    meaning: "A specialist failed or timed out. The report is not a complete success.",
    next: "Read which step failed, then investigate again if you need to.",
  },
  cancelled: {
    label: "Cancelled",
    tone: "warning",
    meaning: "The worker stopped before the run finished. It was not marked complete.",
    next: "Start the investigation again if you still need an answer.",
  },
  resolved: { label: "Resolved", tone: "healthy", meaning: "This incident is closed.", next: "You can still ask a follow-up." },
  failed: { label: "Failed", tone: "critical", meaning: "The run or the fix did not succeed.", next: "Read the report, then start again if you need to." },
  escalated: { label: "Escalated", tone: "warning", meaning: "The run stopped without applying a fix.", next: "Read why, then decide if a person should take it from here." },
  pending: { label: "Waiting", tone: "approval", meaning: "A decision has not been recorded yet.", next: "Choose approve, request changes, or reject." },
  approve: { label: "Approved", tone: "healthy", meaning: "You approved the change.", next: "The simulator applies it, then health is checked again." },
  reject: { label: "Rejected", tone: "critical", meaning: "You rejected the change.", next: "Nothing is executed. The report still gets written." },
  request_changes: { label: "Changes requested", tone: "warning", meaning: "You sent the plan back.", next: "Nothing is executed." },
  supported: { label: "Supported", tone: "healthy", meaning: "The records support this cause.", next: "A fix may be proposed next." },
  insufficient: { label: "Not enough evidence", tone: "warning", meaning: "The records do not support one cause.", next: "No fix should be applied." },
  rejected: { label: "Rejected", tone: "critical", meaning: "A claim was checked and did not hold.", next: "No fix should follow that claim." },
  multiple: { label: "More than one cause", tone: "warning", meaning: "Several problems are present at once.", next: "Do not treat this as a single fix." },
  needs_more: { label: "Another round", tone: "info", meaning: "The verifier wants one more pass. Two rounds is the maximum.", next: "Specialists look again, then the verifier decides." },
  plausible: {
    label: "Leading hypothesis, not verified",
    tone: "warning",
    meaning: "This is a hypothesis. The stored evidence does not verify it.",
    next: "Read the missing evidence before treating it as the cause.",
  },
};

export const glossary: Record<string, { term: string; definition: string }> = {
  hypothesis: {
    term: "Hypothesis",
    definition: "A possible cause. It lists the evidence that supports it, contradicts it, or is still missing.",
  },
  evidence: {
    term: "Evidence",
    definition: "A record a tool actually returned, such as a log line or a metric. The report may only cite these.",
  },
  verifier: {
    term: "Verifier",
    definition: "The step that accepts a cause, asks for one more round, or stops. It does not invent a new story.",
  },
  blastRadius: {
    term: "Blast radius",
    definition: "The services downstream of the one that is failing. A change here can affect them too.",
  },
  dryRun: {
    term: "Dry run",
    definition: "A test of the fix that does not change anything. You see the result before you approve.",
  },
  rollback: {
    term: "Rollback",
    definition: "How to undo the change if it does not help.",
  },
  recovery: {
    term: "Recovery check",
    definition: "A separate read of health after the fix. It does not trust the tool's own success message.",
  },
  episodic: {
    term: "Episodic memory",
    definition: "What happened in this investigation. A failed or unfinished run stays a candidate, not a fact.",
  },
  semantic: {
    term: "Semantic memory",
    definition: "A pattern saved only after a supported cause and a successful recovery. It expires in 90 days.",
  },
  procedural: {
    term: "Procedural memory",
    definition: "An approved procedure. The system never writes one by itself.",
  },
  candidate: {
    term: "Candidate",
    definition: "A memory that is not trusted yet. It is a note, not verified knowledge.",
  },
  verified: {
    term: "Verified",
    definition: "A memory the policy gate accepted after a real check, not a guess.",
  },
  simulated: {
    term: "Simulated telemetry",
    definition: "Logs, metrics, traces, and health in a sandbox are generated. They are not from a live cluster.",
  },
};

export const causeCopy: Record<string, { title: string; found: string; fix: string }> = {
  connection_pool_exhaustion: {
    title: "Database connections ran out",
    found: "Requests fail because every database connection is already in use.",
    fix: "Raise the database pool size on the affected service.",
  },
  bad_deployment: {
    title: "A bad release",
    found: "Errors started shortly after a deployment. The release is the likely cause.",
    fix: "Roll the service back to the previous release.",
  },
  high_cpu: {
    title: "CPU is saturated",
    found: "The service is using almost all of its CPU, so requests stall.",
    fix: "Restart the service.",
  },
  slow_query: {
    title: "A slow database query",
    found: "Orders are slow because one database read takes several seconds.",
    fix: "Turn on the orders and customer index.",
  },
  redis_connection_failure: {
    title: "Cache is unreachable",
    found: "Clients cannot connect to Redis, so requests fail.",
    fix: "Restart Redis.",
  },
  upstream_timeout: {
    title: "An outside provider is timing out",
    found: "Calls hang, then fail, while waiting on a provider.",
    fix: "Turn on the provider fallback.",
  },
  auth_config_error: {
    title: "Sign-in config is wrong",
    found: "Authentication fails because the token issuer does not match.",
    fix: "Correct the JWT issuer on the auth service.",
  },
};

export function tidyRecord(value?: string | null): string {
  if (!value) return "";
  return value.replaceAll("(s)", "").replace(/\.{2,}/g, ".").trim();
}

export function explainFinding(input: {
  category?: string | null;
  statement?: string | null;
  status?: string | null;
  modelMode?: string | null;
}): { headline: string; detail: string } {
  if (input.modelMode === "unconfigured") {
    return {
      headline: insufficientSentence,
      detail:
        "This is a real investigation, and no model is configured. No logs, metrics, or traces were invented. A sandbox example can still be investigated without a model.",
    };
  }
  if (input.status === "insufficient" || input.statement === insufficientSentence || input.status === "rejected" || input.status === "multiple") {
    return { headline: insufficientSentence, detail: insufficientHelp };
  }
  const known = input.category ? causeCopy[input.category] : undefined;
  if (known) {
    return { headline: known.title, detail: `${known.found} ${known.fix}` };
  }
  const statement = tidyRecord(input.statement);
  return { headline: statement || "No cause yet.", detail: "" };
}

export const insufficientSentence = "Insufficient evidence to determine the root cause.";

export const insufficientHelp =
  "The verifier stopped because the records do not support one cause. No fix was applied.";

export const pageHelp: Record<string, { subtitle: string; help: string }> = {
  dashboard: {
    subtitle: "Counts from stored investigations. Meters show the current snapshot, not a trend.",
    help: "Open incidents are still active. A pending approval means a simulated fix is waiting for you.",
  },
  incidents: {
    subtitle: "Real investigations start from a description. Sandbox rows are labelled simulated.",
    help: "Search by title or INC id. Sandbox examples use generated telemetry and never touch a real system.",
  },
  services: {
    subtitle: "How the demo services connect, and whether the sandbox says they are healthy.",
    help: "Health numbers are simulated and apply to sandbox incidents. Connectors stay off until a real test succeeds.",
  },
  memory: {
    subtitle: "Notes from finished investigations, plus procedures you add. Later runs can look them up. They are not proof of a new incident.",
    help: "What happened is saved after a finished run. What we learned is saved only after a supported cause and a successful recovery, and it expires in 90 days. Approved procedures are written only by a person.",
  },
  evaluations: {
    subtitle: "The same 12 scenarios, scored on the real graph. Approvals are automatic only inside this lab.",
    help: "A pass means the run matched the designed outcome. It is not a live production score.",
  },
  settings: {
    subtitle: "Your profile, password, and which narrator is phrasing summaries.",
    help: "The API key is never shown. Rules-v1 is a scripted narrator, not an AI model.",
  },
  activity: {
    subtitle: "Events saved from investigation runs. This list is not a preview animation.",
    help: "Open an investigation to see the step it belongs to.",
  },
  evidence: {
    subtitle: "Every record the agents found or you uploaded, in one place. Each investigation's findings cite these items.",
    help: "Evidence is a record a tool returned or a file you uploaded. Verified means it was checked against a tool result. Unverified means the text was extracted or uploaded and has not been checked. Simulated means it came from the sandbox. Findings cite these records.",
  },
};

export const tabIntros: Record<string, string> = {
  overview: "The short version: what happened, what was found, and what you should do next.",
  investigation: "How the run moved from specialists to a cause. This is the live flow.",
  agents: "Which specialists ran, and the short events they produced. Private reasoning is not stored.",
  evidence: "Raw records the agents found. Every claim in the report links back to one of these.",
  timeline: "The same events, in order, in plain language.",
  remediation: "The one proposed fix, if any. Nothing runs until you approve it.",
  report: "The written record. Citations that do not match a stored evidence id are dropped.",
};

export const stageLabels = [
  { id: "received", label: "Received" },
  { id: "specialists", label: "Choose specialists" },
  { id: "evidence", label: "Gather evidence" },
  { id: "hypotheses", label: "Form hypotheses" },
  { id: "verify", label: "Verify" },
  { id: "plan", label: "Plan fix" },
  { id: "approval", label: "Your approval" },
  { id: "execute", label: "Apply fix" },
  { id: "recovery", label: "Check recovery" },
  { id: "report", label: "Report and memory" },
] as const;

export type StageId = (typeof stageLabels)[number]["id"];

export function lookupScenario(key: string | null | undefined): ScenarioCopy | null {
  if (!key) return null;
  return scenarioCopy[key] ?? null;
}

export function lookupTool(name: string | null | undefined): ToolCopy {
  if (!name) return { name: "Unknown tool", purpose: "This tool is not in the catalog.", access: "read" };
  return toolCopy[name] ?? { name: humanize(name), purpose: "A tool call recorded on this run.", access: "read" };
}

export function lookupEvent(kind: string | null | undefined): EventCopy {
  if (!kind) return { title: "Update", sentence: "The run posted an update.", tone: "neutral" };
  return (
    eventCopy[kind] ?? {
      title: humanize(kind),
      sentence: "The run recorded a step.",
      tone: "neutral",
    }
  );
}

export function lookupStatus(status: string | null | undefined): StatusCopy {
  if (!status) return { label: "Unknown", tone: "neutral", meaning: "This state is not recognised.", next: "Refresh the page." };
  return (
    statusCopy[status] ?? {
      label: humanize(status),
      tone: "neutral",
      meaning: "The system saved this state.",
      next: "Open the incident to see the latest step.",
    }
  );
}

export function humanize(value: string): string {
  const cleaned = value.replaceAll("_", " ").replaceAll("-", " ").trim();
  if (!cleaned) return "Update";
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

export function modelExplanation(active: string | undefined, model: string | undefined): { title: string; body: string } {
  const name = (model || "").toLowerCase();
  const mode = (active || "").toLowerCase();
  if (mode.includes("groq") || name.includes("llama") || name.includes("groq")) {
    return {
      title: `Groq ${model || "model"}`,
      body: "Used only to phrase the summary. The evidence still comes from the analyzers, not from the model.",
    };
  }
  return {
    title: "Rules-based narrator (rules-v1)",
    body: "No AI model is used. A fixed narrator writes the summary from the evidence the tools returned.",
  };
}

export function riskLabel(risk: string | undefined): { label: string; tone: Tone; help: string } {
  const value = (risk || "").toLowerCase();
  if (value.includes("high") || value.includes("critical")) {
    return { label: "High risk", tone: "critical", help: "This change can affect more than the one failing service." };
  }
  if (value.includes("medium") || value.includes("med")) {
    return { label: "Medium risk", tone: "warning", help: "This change is limited, but it still needs a person." };
  }
  if (value.includes("low")) {
    return { label: "Low risk", tone: "healthy", help: "The change is small and can be undone." };
  }
  return { label: risk ? humanize(risk) : "Risk not stated", tone: "neutral", help: "Read the impact and the rollback before you decide." };
}

export { followUpCopy, suggestedQuestions } from "./follow-up";
export { evidenceCopy } from "./evidence";

export function relativeTime(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const minutes = Math.round((now - then) / 60000);
  if (Math.abs(minutes) < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} hr ago`;
  return new Date(iso).toLocaleString();
}
