export type TermId = "evidence" | "hypothesis" | "verifier" | "dryRun" | "blastRadius";

export type StepId = "evidence" | "cause" | "approve" | "check" | "report";

export type HowStep = {
  id: StepId;
  title: string;
  summary: string;
  what: string;
  why: string;
  chips: string[];
  human?: boolean;
  technical: string;
};

export const HOW_HEADING = {
  eyebrow: "How it works",
  title: "Five steps. One human gate.",
  subcopy:
    "Follow one real incident (INC-1042, a bad deploy) from alert to verified recovery. All telemetry is simulated; the workflow is real.",
} as const;

export const HOW_STEPS: HowStep[] = [
  {
    id: "evidence",
    title: "Gather evidence",
    summary: "Four agents read logs, numbers, traces, and recent releases.",
    what: "Four specialist agents look at your system: the logs, the numbers (metrics), the request traces, and recent releases.",
    why: "They can only read. They can't restart or change anything.",
    chips: ["Read-only"],
    technical: `search_application_logs  service=payment-service  → EV-101
get_service_metrics      service=payment-service  → EV-102
get_trace_summary        service=payment-service  → EV-103
get_recent_deployments   service=payment-service  → EV-104`,
  },
  {
    id: "cause",
    title: "Work out the cause",
    summary: "Possible causes are checked against what supports them and what is still missing.",
    what: "The system turns the {{evidence}} into possible causes and checks each one against what supports it, what contradicts it, and what is still missing.",
    why: "A cause is only accepted if the {{evidence}} holds up. If it's too thin, the report says: Insufficient evidence to determine the root cause.",
    chips: ["Evidence check"],
    technical: `hypothesis: bad_deployment
service: payment-service
version: v1.8.4
supporting: EV-101, EV-102, EV-104
contradicting: none
missing: no error spike before the release
verifier: accept · round 1 of 2

unclear case
contradicting: EV-210 metrics stayed normal
verifier: reject`,
  },
  {
    id: "approve",
    title: "You approve the fix",
    summary: "One suggested fix waits until a person decides.",
    what: "A planner suggests ONE fix and tests it with a {{dryRun}}. Then everything stops and waits for you.",
    why: "Nothing is changed until a person clicks Approve.",
    chips: ["Human decision"],
    human: true,
    technical: `action: rollback_demo_deployment
arguments: service=payment-service to=v1.8.3
dry_run: true
risk: medium
affected: payment-service, api-gateway`,
  },
  {
    id: "check",
    title: "Check that it really worked",
    summary: "Health is read again and checked independently of the tool's own success message.",
    what: "After the fix runs, the system looks at service health again. It does not trust the tool's own \"success\" message.",
    why: "If the wrong action was taken, the incident is reported as not recovered.",
    chips: ["Checked independently"],
    technical: `get_service_health  service=payment-service
before: error_rate 0.42
after:  error_rate 0.01
verdict: recovered

wrong fix
after: error_rate 0.40
verdict: not_recovered`,
  },
  {
    id: "report",
    title: "Get a report you can trust",
    summary: "The write-up cites only evidence that really exists.",
    what: "A report explains what happened, what was found, what was done and the result. Every claim links to real {{evidence}}.",
    why: "Citations that don't match real {{evidence}} are dropped automatically. What the system learns is stored through a strict memory policy.",
    chips: ["Cited evidence", "Memory policy"],
    technical: `claims must cite EV-101, EV-102, EV-104
dropped: any citation id not in this run
memory.episodic: written after the run
memory.semantic: allowed for 90 days after verified recovery
memory.procedural: never written automatically`,
  },
];

export const GLOSSARY: Record<TermId, string> = {
  evidence: "A record the agents actually retrieved, tagged with an id like EV-101. Claims have to point at one of these.",
  hypothesis: "A possible cause. It stays a guess until the supporting and contradicting records are checked.",
  verifier: "A second pass that accepts a cause, asks for one more round (two at most), or stops.",
  dryRun: "A test of the fix that changes nothing. It shows what would happen before a person decides.",
  blastRadius: "The services that could feel the fix, not just the one being changed.",
};

export const EVIDENCE_CARDS = [
  {
    id: "logs",
    title: "Logs",
    finding: "Payment service errors started 4 min after a release",
    evidenceId: "EV-101",
    tool: "search_application_logs · payment-service",
  },
  {
    id: "metrics",
    title: "Metrics",
    finding: "Error rate jumped to 42%",
    evidenceId: "EV-102",
    tool: "get_service_metrics · payment-service",
  },
  {
    id: "traces",
    title: "Traces",
    finding: "Slow calls at the payment step",
    evidenceId: "EV-103",
    tool: "get_trace_summary · payment-service",
  },
  {
    id: "deploys",
    title: "Deploys",
    finding: "Release v1.8.4 shipped just before",
    evidenceId: "EV-104",
    tool: "get_recent_deployments · payment-service",
  },
] as const;

export const EVIDENCE_NOTE = "The calls are real. The records are simulated.";

export const CAUSE_ACCEPTED = {
  title: "Bad deploy of payment-service (v1.8.4)",
  supports: [
    { text: "Errors started 4 minutes after the release", id: "EV-101" },
    { text: "Error rate jumped to 42%", id: "EV-102" },
    { text: "Release v1.8.4 shipped just before", id: "EV-104" },
  ],
  contradicts: [] as { text: string; id: string }[],
  missing: ["No error spike before the release"],
  verdict: "Round 1 of 2 · Verifier: accepted",
  accepted: true,
};

export const CAUSE_UNCLEAR = {
  title: "Bad deploy of payment-service (v1.8.4)",
  supports: [] as { text: string; id: string }[],
  contradicts: [{ text: "Metrics look normal across the window", id: "EV-210" }],
  missing: ["No release sits inside the symptom window"],
  verdict: "Round 1 of 2 · Verifier: rejected",
  accepted: false,
};

export const APPROVAL_CARD = {
  action: "Roll back payment-service to v1.8.3",
  why: "Errors (EV-101) and the error-rate jump (EV-102) start just after v1.8.4 (EV-104).",
  risk: "Medium",
  affected: ["Payment Service", "API Gateway"],
  undo: "Ship v1.8.4 again if the rollback is wrong.",
  dryRun: "Test passed — no changes were made",
  consequences: {
    approve: "The fix runs in the simulator, then health is checked again.",
    changes: "The planner picks a different fix. Nothing runs.",
    reject: "The run stops. The idea is kept only as a candidate note.",
  },
};

export const RECOVERY_COPY = {
  before: "42%",
  after: "~0%",
  wrong: "40%",
  ok: "Recovered. Health was read again after the fix.",
  bad: "Not recovered. The action finished, but health is still bad, so the incident is reported as not recovered.",
  services: ["Payment Service", "API Gateway"],
};

export const REPORT_DOC = {
  summary: [
    "Payment errors started minutes after release v1.8.4.",
    "The cause was checked against logs, metrics, and the release record.",
    "A person approved a rollback, and health recovered.",
  ],
  cause: "Bad deploy of payment-service v1.8.4.",
  timeline: ["Alert opened", "Evidence gathered", "Cause accepted", "Person approved", "Health recovered"],
  result: "Rolled back to v1.8.3. Error rate returned to normal.",
  cites: [
    { id: "EV-101", label: "Logs: errors started after the release" },
    { id: "EV-102", label: "Metrics: error rate 42%" },
    { id: "EV-104", label: "Deploys: v1.8.4 shipped just before" },
  ],
  memory: [
    { label: "Episodic", note: "verified", tone: "good" as const },
    { label: "Semantic", note: "expires in 90 days", tone: "info" as const },
    { label: "Procedural", note: "never written automatically", tone: "muted" as const },
  ],
};

export const HOW_CTA = {
  line: "Try it yourself: open INC-1042 and press Investigate.",
  console: "Open the console",
  demo: "Use the demo account",
};
