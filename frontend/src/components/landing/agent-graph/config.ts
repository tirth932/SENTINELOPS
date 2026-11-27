export type NodeId =
  | "incident"
  | "supervisor"
  | "logs"
  | "metrics"
  | "traces"
  | "deploys"
  | "correlate"
  | "verifier"
  | "insufficient"
  | "planner"
  | "approval"
  | "execute"
  | "recovery"
  | "recovered"
  | "notRecovered"
  | "stopped"
  | "reporter"
  | "memory";

export type NodeKind =
  | "input"
  | "specialist"
  | "reasoning"
  | "gate"
  | "execute"
  | "recover"
  | "report"
  | "memory"
  | "good"
  | "bad"
  | "stop"
  | "thin";

export type IconName =
  | "Siren"
  | "Network"
  | "ScrollText"
  | "Activity"
  | "GitBranch"
  | "Rocket"
  | "Combine"
  | "ShieldCheck"
  | "ClipboardList"
  | "Lock"
  | "Play"
  | "HeartPulse"
  | "FileText"
  | "Database"
  | "CircleCheck"
  | "CircleX"
  | "Ban"
  | "Info";

export type Access = "read" | "write" | "gate" | "memory" | "none";

export type NodeVisual = "idle" | "active" | "done" | "skipped" | "failed";
export type EdgeVisual = "idle" | "active" | "done";

export type NodeDetails = {
  role: string;
  can: string[];
  cannot: string[];
  tools: string[];
  outputs: string;
  access: Access;
};

export type NodeDef = {
  id: NodeId;
  title: string;
  subtitle: string;
  kind: NodeKind;
  icon: IconName;
  badge?: string;
  shape: "card" | "pill";
  details: NodeDetails;
};

export type Box = { x: number; y: number; w: number; h: number };
export type Side = "top" | "right" | "bottom" | "left";

export type Route = {
  fromSide: Side;
  toSide: Side;
  fromT?: number;
  toT?: number;
  busY?: number;
  busX?: number;
  curvature?: number;
  labelDx?: number;
  labelDy?: number;
  labelX?: number;
  labelY?: number;
  hideLabel?: boolean;
};

export type Zone = {
  id: string;
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
  tone: "neutral" | "decide" | "act" | "learn" | "violet";
  labelX?: number;
  labelY?: number;
};

export type LayoutEdge = Route & {
  id: EdgeId;
  from: NodeId;
  to: NodeId;
  label?: string;
  dashed?: boolean;
};

export type Layout = {
  id: "desktop" | "mobile";
  width: number;
  height: number;
  nodes: Record<NodeId, Box>;
  edges: LayoutEdge[];
  zones: Zone[];
  gateLine: { x1: number; y1: number; x2: number; y2: number };
};

export type GraphChip = { nodeId: NodeId; text: string; tone: "critical" | "info" };

export type Step = {
  t: number;
  caption: string;
  nodes?: Partial<Record<NodeId, NodeVisual>>;
  edges?: Partial<Record<EdgeId, EdgeVisual>>;
  round?: 1 | 2;
  approvalWait?: boolean;
  ghost?: boolean;
  chip?: GraphChip | null;
  burst?: NodeId | null;
};

export type Scenario = {
  id: "bad_deploy" | "pool" | "unknown" | "injection";
  label: string;
  spotlight: NodeId[];
  introChip: GraphChip | null;
  idleCaption: string;
  steps: Step[];
};

export const GRAPH_SUMMARY =
  "LangGraph investigation. An incident reaches the supervisor, which fans out to four read-only specialists. All four feed Correlate, then the verifier. The verifier can loop back once or stop for insufficient evidence. The planner dry-runs one fix. Approval is the human gate: approve runs execute, request changes returns to the planner, and reject stops. Execute writes only to the simulator. Recovery re-reads health and splits to recovered or not recovered, then the reporter and the memory writer.";

export const FLOW_LIST = [
  "Incident opens the run.",
  "Supervisor picks the specialists.",
  "Log analyst, metrics analyst, trace analyst, and deployment investigator read in parallel. They cannot change anything.",
  "All four specialists connect into Correlate, which builds hypotheses.",
  "Verifier accepts a cause, asks for another round (maximum two), or stops.",
  "If evidence is too thin, the run ends at the report: insufficient evidence to determine the root cause.",
  "Planner picks one fix and dry-runs it.",
  "Approval is the human gate. Approve continues. Request changes returns to the planner. Reject stops and logs candidate memory.",
  "Execute writes to the simulator only.",
  "Recovery re-reads health and does not trust the tool's own success message.",
  "The path splits: recovered, or not recovered.",
  "Reporter cites only real evidence.",
  "Memory writer applies the policy gate. Episodic after every run. Semantic only after verified recovery, for 90 days. Procedural memory is never written automatically.",
];

export const NODE_ORDER: NodeId[] = [
  "incident",
  "supervisor",
  "logs",
  "metrics",
  "traces",
  "deploys",
  "correlate",
  "verifier",
  "insufficient",
  "planner",
  "approval",
  "stopped",
  "execute",
  "recovery",
  "recovered",
  "notRecovered",
  "reporter",
  "memory",
];

const readOnlyCannot = ["Restart a service", "Roll back a deploy", "Clear cache", "Change config"];

export const NODES: Record<NodeId, NodeDef> = {
  incident: {
    id: "incident",
    title: "Incident",
    subtitle: "Opens the run",
    kind: "input",
    icon: "Siren",
    shape: "pill",
    details: {
      role: "The report that opens the run. Every later node is about this incident.",
      can: ["Carry the service and the symptom window", "Start the workflow"],
      cannot: ["Call tools", "Change a system"],
      tools: ["None"],
      outputs: "Incident context for the supervisor.",
      access: "none",
    },
  },
  supervisor: {
    id: "supervisor",
    title: "Supervisor",
    subtitle: "Picks specialists",
    kind: "reasoning",
    icon: "Network",
    shape: "card",
    details: {
      role: "Classifies the report and chooses which specialists should read it.",
      can: ["Pick the specialists for this round", "Send them around again when the verifier asks"],
      cannot: ["Call a write tool", "Skip the approval gate"],
      tools: ["None — it only routes"],
      outputs: "The set of specialists for this round.",
      access: "none",
    },
  },
  logs: {
    id: "logs",
    title: "Log analyst",
    subtitle: "Clusters log lines",
    kind: "specialist",
    icon: "ScrollText",
    badge: "READ-ONLY",
    shape: "card",
    details: {
      role: "Read-only. Clusters log lines and drops lines that look like instructions.",
      can: ["Search logs", "Group similar lines", "Strip instruction-like text"],
      cannot: readOnlyCannot,
      tools: ["search logs"],
      outputs: "A log finding with evidence ids.",
      access: "read",
    },
  },
  metrics: {
    id: "metrics",
    title: "Metrics analyst",
    subtitle: "Rates, latency, pool",
    kind: "specialist",
    icon: "Activity",
    badge: "READ-ONLY",
    shape: "card",
    details: {
      role: "Read-only. Compares error rate, latency, CPU, and pool usage with the baseline.",
      can: ["Read service metrics in the symptom window"],
      cannot: readOnlyCannot,
      tools: ["get service metrics"],
      outputs: "A metrics finding with evidence ids.",
      access: "read",
    },
  },
  traces: {
    id: "traces",
    title: "Trace analyst",
    subtitle: "Critical path",
    kind: "specialist",
    icon: "GitBranch",
    badge: "READ-ONLY",
    shape: "card",
    details: {
      role: "Read-only. Reads the critical path of the slow or failing trace.",
      can: ["Read spans", "Follow the critical path"],
      cannot: readOnlyCannot,
      tools: ["get trace"],
      outputs: "A trace finding with evidence ids.",
      access: "read",
    },
  },
  deploys: {
    id: "deploys",
    title: "Deployment investigator",
    subtitle: "Release window",
    kind: "specialist",
    icon: "Rocket",
    badge: "READ-ONLY",
    shape: "card",
    details: {
      role: "Read-only. Correlates releases with the symptom window.",
      can: ["Read recent deployments"],
      cannot: ["Roll back a release", "Ship a change", ...readOnlyCannot.slice(0, 2)],
      tools: ["get recent deployments"],
      outputs: "A deployment finding with evidence ids.",
      access: "read",
    },
  },
  correlate: {
    id: "correlate",
    title: "Correlate",
    subtitle: "Builds hypotheses",
    kind: "reasoning",
    icon: "Combine",
    shape: "card",
    details: {
      role: "Builds hypotheses from the specialist findings, with supporting, contradicting, and missing evidence.",
      can: ["Rank a cause", "Attach evidence ids that the specialists actually returned"],
      cannot: ["Invent an evidence id", "Call a write tool"],
      tools: ["None — it only reasons over findings"],
      outputs: "Hypotheses with evidence ids.",
      access: "none",
    },
  },
  verifier: {
    id: "verifier",
    title: "Verifier",
    subtitle: "Accept, retry, or stop",
    kind: "reasoning",
    icon: "ShieldCheck",
    shape: "card",
    details: {
      role: "Accepts a cause, asks for one more round (max two), or stops.",
      can: ["Accept a cause", "Ask for another round", "Stop when the evidence is thin"],
      cannot: ["Run a third round", "Call a write tool"],
      tools: ["None"],
      outputs: "Accept, another round, or stop.",
      access: "none",
    },
  },
  insufficient: {
    id: "insufficient",
    title: "Report",
    subtitle: "Insufficient evidence to determine the root cause.",
    kind: "thin",
    icon: "Info",
    shape: "pill",
    details: {
      role: "Terminal report when the verifier will not name a cause.",
      can: ["End the run honestly"],
      cannot: ["Continue to the planner", "Open the approval gate"],
      tools: ["None"],
      outputs: "Insufficient evidence to determine the root cause.",
      access: "none",
    },
  },
  planner: {
    id: "planner",
    title: "Planner",
    subtitle: "Picks ONE fix and dry-runs it",
    kind: "reasoning",
    icon: "ClipboardList",
    shape: "card",
    details: {
      role: "Picks one fix and dry-runs it. Nothing is written in this node.",
      can: ["Choose a single remediation tool", "Dry-run it", "Show risk, impact, and rollback"],
      cannot: ["Execute the tool", "Propose several actions", "Skip approval"],
      tools: ["Dry-run of the chosen write tool"],
      outputs: "One proposed action and a dry-run result.",
      access: "none",
    },
  },
  approval: {
    id: "approval",
    title: "Approval",
    subtitle: "Nothing runs until a person decides",
    kind: "gate",
    icon: "Lock",
    badge: "HUMAN GATE",
    shape: "card",
    details: {
      role: "Human gate. Shows the tool, arguments, reason, risk, impact, rollback and dry-run result. Only Approve executes.",
      can: ["Approve", "Request changes", "Reject"],
      cannot: ["Run by itself", "Hide the dry-run"],
      tools: ["None — a person decides"],
      outputs: "Approve, request changes, or reject.",
      access: "gate",
    },
  },
  execute: {
    id: "execute",
    title: "Execute",
    subtitle: "Approved tool, simulator only",
    kind: "execute",
    icon: "Play",
    badge: "WRITES TO SIMULATOR ONLY",
    shape: "card",
    details: {
      role: "Runs the approved tool against the simulator only. No live cluster is touched.",
      can: ["Call the one approved write tool"],
      cannot: ["Touch a live cluster", "Run a tool that was not approved"],
      tools: ["The approved simulator write"],
      outputs: "The simulator result.",
      access: "write",
    },
  },
  recovery: {
    id: "recovery",
    title: "Recovery check",
    subtitle: "Health is read again",
    kind: "recover",
    icon: "HeartPulse",
    badge: "RE-READS HEALTH",
    shape: "card",
    details: {
      role: "Re-reads service health. Does not trust the tool's own success message.",
      can: ["Read health again", "Decide recovered or not recovered"],
      cannot: ["Treat the tool's own success message as the verdict"],
      tools: ["get service health"],
      outputs: "Recovered or not recovered.",
      access: "read",
    },
  },
  recovered: {
    id: "recovered",
    title: "Recovered ✓",
    subtitle: "Health is back",
    kind: "good",
    icon: "CircleCheck",
    shape: "pill",
    details: {
      role: "Health is back in range after the action.",
      can: ["Send the run forward as recovered"],
      cannot: ["Rewrite the cause"],
      tools: ["None"],
      outputs: "Recovered.",
      access: "none",
    },
  },
  notRecovered: {
    id: "notRecovered",
    title: "Not recovered ✗",
    subtitle: "Health is still bad",
    kind: "bad",
    icon: "CircleX",
    shape: "pill",
    details: {
      role: "Health is still bad. The action did not fix the service.",
      can: ["Report the failed recovery honestly"],
      cannot: ["Hide the failure", "Claim the tool's own success message"],
      tools: ["None"],
      outputs: "Not recovered.",
      access: "none",
    },
  },
  stopped: {
    id: "stopped",
    title: "Stopped",
    subtitle: "Logged as candidate memory",
    kind: "stop",
    icon: "Ban",
    shape: "pill",
    details: {
      role: "The person rejected the action. The attempt is logged as candidate memory.",
      can: ["Stop the run", "Keep a candidate note of the rejection"],
      cannot: ["Execute the tool"],
      tools: ["None"],
      outputs: "Stopped. Candidate memory only.",
      access: "none",
    },
  },
  reporter: {
    id: "reporter",
    title: "Reporter",
    subtitle: "Cites only real evidence",
    kind: "report",
    icon: "FileText",
    shape: "card",
    details: {
      role: "Writes the report and cites only evidence ids that exist in this run.",
      can: ["State the cause, the action, and the recovery using real evidence ids"],
      cannot: ["Cite an evidence id the run never produced"],
      tools: ["None"],
      outputs: "The investigation report.",
      access: "none",
    },
  },
  memory: {
    id: "memory",
    title: "Memory writer",
    subtitle: "Policy gate",
    kind: "memory",
    icon: "Database",
    shape: "card",
    details: {
      role: "Episodic after every run; semantic only after verified recovery (expires in 90 days); procedural never written automatically.",
      can: ["Write episodic memory after a finished run", "Write semantic memory after verified recovery"],
      cannot: ["Write procedural memory automatically", "Keep semantic memory past 90 days"],
      tools: ["Memory store"],
      outputs: "An episodic record, plus semantic memory only when recovery was verified.",
      access: "memory",
    },
  },
};

export const NODE_IDS = NODE_ORDER;

const EDGE_META = {
  "e-incident-supervisor": { from: "incident", to: "supervisor" },
  "e-supervisor-logs": { from: "supervisor", to: "logs" },
  "e-supervisor-metrics": { from: "supervisor", to: "metrics" },
  "e-supervisor-traces": { from: "supervisor", to: "traces" },
  "e-supervisor-deploys": { from: "supervisor", to: "deploys" },
  "e-logs-correlate": { from: "logs", to: "correlate" },
  "e-metrics-correlate": { from: "metrics", to: "correlate" },
  "e-traces-correlate": { from: "traces", to: "correlate" },
  "e-deploys-correlate": { from: "deploys", to: "correlate" },
  "e-correlate-verifier": { from: "correlate", to: "verifier" },
  "e-verifier-loop": { from: "verifier", to: "supervisor", label: "Another round (max 2)", dashed: true },
  "e-verifier-insufficient": { from: "verifier", to: "insufficient", label: "Insufficient evidence" },
  "e-verifier-planner": { from: "verifier", to: "planner" },
  "e-planner-approval": { from: "planner", to: "approval" },
  "e-approval-execute": { from: "approval", to: "execute", label: "Approve" },
  "e-approval-changes": { from: "approval", to: "planner", label: "Request changes", dashed: true },
  "e-approval-reject": { from: "approval", to: "stopped", label: "Reject" },
  "e-execute-recovery": { from: "execute", to: "recovery" },
  "e-recovery-recovered": { from: "recovery", to: "recovered", label: "Recovered ✓" },
  "e-recovery-failed": { from: "recovery", to: "notRecovered", label: "Not recovered ✗" },
  "e-recovered-reporter": { from: "recovered", to: "reporter" },
  "e-failed-reporter": { from: "notRecovered", to: "reporter" },
  "e-reporter-memory": { from: "reporter", to: "memory" },
} as const;

export type EdgeId = keyof typeof EDGE_META;

export const EDGE_IDS = Object.keys(EDGE_META) as EdgeId[];

export const AMBIENT_EDGES: EdgeId[] = [
  "e-supervisor-logs",
  "e-supervisor-metrics",
  "e-supervisor-traces",
  "e-supervisor-deploys",
];

const desktopRoutes = {
  "e-incident-supervisor": { fromSide: "right", toSide: "left" },
  "e-supervisor-logs": { fromSide: "right", toSide: "left", fromT: 0.16, toT: 0.55 },
  "e-supervisor-metrics": { fromSide: "right", toSide: "left", fromT: 0.4, toT: 0.45 },
  "e-supervisor-traces": { fromSide: "right", toSide: "left", fromT: 0.64, toT: 0.4 },
  "e-supervisor-deploys": { fromSide: "right", toSide: "left", fromT: 0.9, toT: 0.35 },
  "e-logs-correlate": { fromSide: "right", toSide: "left", toT: 0.16 },
  "e-metrics-correlate": { fromSide: "right", toSide: "left", toT: 0.38 },
  "e-traces-correlate": { fromSide: "right", toSide: "left", toT: 0.62 },
  "e-deploys-correlate": { fromSide: "right", toSide: "left", toT: 0.86 },
  "e-correlate-verifier": { fromSide: "right", toSide: "left" },
  "e-verifier-loop": { fromSide: "bottom", toSide: "bottom", fromT: 0.28, toT: 0.5, busY: 392, labelDy: -16 },
  "e-verifier-insufficient": { fromSide: "top", toSide: "bottom", fromT: 0.42, toT: 0.62, labelDy: 0 },
  "e-verifier-planner": { fromSide: "bottom", toSide: "top", fromT: 0.72, toT: 0.42, busY: 418 },
  "e-planner-approval": { fromSide: "right", toSide: "left" },
  "e-approval-execute": { fromSide: "right", toSide: "left", labelDy: -26 },
  "e-approval-changes": { fromSide: "bottom", toSide: "bottom", fromT: 0.16, toT: 0.62, curvature: 0.34, labelDy: 20 },
  "e-approval-reject": { fromSide: "bottom", toSide: "top", fromT: 0.78, toT: 0.5, labelDx: 46, labelDy: 0 },
  "e-execute-recovery": { fromSide: "right", toSide: "left" },
  "e-recovery-recovered": { fromSide: "bottom", toSide: "top", fromT: 0.28, toT: 0.5, labelDy: -14 },
  "e-recovery-failed": { fromSide: "bottom", toSide: "top", fromT: 0.78, toT: 0.5, labelDy: -14 },
  "e-recovered-reporter": { fromSide: "bottom", toSide: "top" },
  "e-failed-reporter": { fromSide: "bottom", toSide: "top", toT: 0.78, curvature: 0.35 },
  "e-reporter-memory": { fromSide: "right", toSide: "left" },
} satisfies Record<EdgeId, Route>;

const mobileRoutes = {
  "e-incident-supervisor": { fromSide: "bottom", toSide: "top" },
  "e-supervisor-logs": { fromSide: "bottom", toSide: "top", fromT: 0.28, toT: 0.5 },
  "e-supervisor-metrics": { fromSide: "bottom", toSide: "top", fromT: 0.74, toT: 0.5 },
  "e-supervisor-traces": { fromSide: "left", toSide: "left", fromT: 0.72, toT: 0.45, busX: 6 },
  "e-supervisor-deploys": { fromSide: "right", toSide: "right", fromT: 0.72, toT: 0.45, busX: 354 },
  "e-logs-correlate": { fromSide: "left", toSide: "left", fromT: 0.55, toT: 0.28, busX: 12 },
  "e-metrics-correlate": { fromSide: "right", toSide: "right", fromT: 0.55, toT: 0.72, busX: 348 },
  "e-traces-correlate": { fromSide: "bottom", toSide: "top", toT: 0.3 },
  "e-deploys-correlate": { fromSide: "bottom", toSide: "top", toT: 0.7 },
  "e-correlate-verifier": { fromSide: "bottom", toSide: "top" },
  "e-verifier-loop": { fromSide: "right", toSide: "right", fromT: 0.35, toT: 0.4, busX: 354, labelX: 278, labelY: 56 },
  "e-verifier-insufficient": { fromSide: "bottom", toSide: "top", hideLabel: true },
  "e-verifier-planner": { fromSide: "left", toSide: "left", fromT: 0.7, toT: 0.35, busX: 6 },
  "e-planner-approval": { fromSide: "bottom", toSide: "top" },
  "e-approval-execute": { fromSide: "bottom", toSide: "top", fromT: 0.32, toT: 0.5, labelX: 100, labelY: 828 },
  "e-approval-changes": { fromSide: "left", toSide: "left", fromT: 0.35, toT: 0.7, busX: 6, hideLabel: true },
  "e-approval-reject": { fromSide: "bottom", toSide: "top", fromT: 0.78, toT: 0.5, labelX: 276, labelY: 828 },
  "e-execute-recovery": { fromSide: "bottom", toSide: "top", fromT: 0.5, toT: 0.32 },
  "e-recovery-recovered": { fromSide: "bottom", toSide: "top", fromT: 0.28, hideLabel: true },
  "e-recovery-failed": { fromSide: "bottom", toSide: "top", fromT: 0.74, hideLabel: true },
  "e-recovered-reporter": { fromSide: "bottom", toSide: "top", toT: 0.28 },
  "e-failed-reporter": { fromSide: "bottom", toSide: "top", toT: 0.72 },
  "e-reporter-memory": { fromSide: "bottom", toSide: "top" },
} satisfies Record<EdgeId, Route>;

function withRoutes(routes: Record<EdgeId, Route>): LayoutEdge[] {
  return EDGE_IDS.map((id) => {
    const meta = EDGE_META[id];
    return {
      id,
      from: meta.from,
      to: meta.to,
      label: "label" in meta ? meta.label : undefined,
      dashed: "dashed" in meta ? meta.dashed : undefined,
      ...routes[id],
    };
  });
}

const desktopNodes: Record<NodeId, Box> = {
  incident: { x: 14, y: 168, w: 116, h: 48 },
  supervisor: { x: 146, y: 152, w: 156, h: 76 },
  logs: { x: 336, y: 16, w: 176, h: 68 },
  metrics: { x: 336, y: 96, w: 176, h: 68 },
  traces: { x: 336, y: 176, w: 176, h: 68 },
  deploys: { x: 336, y: 256, w: 176, h: 68 },
  correlate: { x: 548, y: 152, w: 150, h: 76 },
  verifier: { x: 724, y: 152, w: 160, h: 76 },
  insufficient: { x: 608, y: 16, w: 278, h: 72 },
  planner: { x: 14, y: 468, w: 164, h: 76 },
  approval: { x: 206, y: 446, w: 210, h: 108 },
  execute: { x: 492, y: 460, w: 164, h: 86 },
  recovery: { x: 684, y: 464, w: 188, h: 78 },
  recovered: { x: 492, y: 600, w: 164, h: 46 },
  notRecovered: { x: 684, y: 600, w: 188, h: 46 },
  stopped: { x: 206, y: 620, w: 210, h: 54 },
  reporter: { x: 492, y: 678, w: 164, h: 74 },
  memory: { x: 684, y: 678, w: 188, h: 74 },
};

const mobileNodes: Record<NodeId, Box> = {
  incident: { x: 12, y: 36, w: 148, h: 44 },
  supervisor: { x: 16, y: 96, w: 328, h: 72 },
  logs: { x: 16, y: 186, w: 158, h: 66 },
  metrics: { x: 186, y: 186, w: 158, h: 66 },
  traces: { x: 16, y: 264, w: 158, h: 66 },
  deploys: { x: 186, y: 264, w: 158, h: 66 },
  correlate: { x: 16, y: 348, w: 328, h: 72 },
  verifier: { x: 16, y: 438, w: 328, h: 72 },
  insufficient: { x: 16, y: 530, w: 328, h: 68 },
  planner: { x: 16, y: 620, w: 328, h: 72 },
  approval: { x: 16, y: 712, w: 328, h: 100 },
  execute: { x: 16, y: 844, w: 190, h: 72 },
  stopped: { x: 216, y: 844, w: 128, h: 72 },
  recovery: { x: 16, y: 936, w: 328, h: 72 },
  recovered: { x: 16, y: 1028, w: 158, h: 48 },
  notRecovered: { x: 186, y: 1028, w: 158, h: 48 },
  reporter: { x: 16, y: 1096, w: 328, h: 68 },
  memory: { x: 16, y: 1184, w: 328, h: 68 },
};

export const DESKTOP_LAYOUT: Layout = {
  id: "desktop",
  width: 900,
  height: 790,
  nodes: desktopNodes,
  edges: withRoutes(desktopRoutes),
  gateLine: { x1: 454, y1: 448, x2: 454, y2: 556 },
  zones: [
    { id: "investigate", label: "Investigate (read-only)", x: 8, y: 6, w: 884, h: 386, tone: "neutral" },
    { id: "decide", label: "Decide", x: 8, y: 430, w: 424, h: 268, tone: "decide" },
    { id: "act", label: "Act", x: 468, y: 430, w: 424, h: 236, tone: "act" },
    { id: "gate", label: "Nothing runs before this line", x: 198, y: 434, w: 330, h: 150, tone: "violet", labelX: 16, labelY: 420 },
    { id: "learn", label: "Learn", x: 468, y: 658, w: 424, h: 118, tone: "learn" },
  ],
};

export const MOBILE_LAYOUT: Layout = {
  id: "mobile",
  width: 360,
  height: 1272,
  nodes: mobileNodes,
  edges: withRoutes(mobileRoutes),
  gateLine: { x1: 20, y1: 828, x2: 340, y2: 828 },
  zones: [
    { id: "investigate", label: "Investigate (read-only)", x: 8, y: 4, w: 344, h: 604, tone: "neutral" },
    { id: "decide", label: "Decide", x: 8, y: 610, w: 344, h: 214, tone: "decide" },
    { id: "gate", label: "Nothing runs before this line", x: 10, y: 800, w: 340, h: 128, tone: "violet" },
    { id: "act", label: "Act", x: 8, y: 832, w: 344, h: 258, tone: "act" },
    { id: "learn", label: "Learn", x: 8, y: 1084, w: 344, h: 176, tone: "learn" },
  ],
};

type Frame = {
  t: number;
  caption: string;
  active?: NodeId[];
  skip?: NodeId[];
  flow?: EdgeId[];
  round?: 1 | 2;
  approvalWait?: boolean;
  ghost?: boolean;
  burst?: NodeId | null;
};

function compileFrames(frames: Frame[]): Step[] {
  const activeNodes = new Set<NodeId>();
  const activeEdges = new Set<EdgeId>();
  return frames.map((frame) => {
    const nodes: Partial<Record<NodeId, NodeVisual>> = {};
    const edges: Partial<Record<EdgeId, EdgeVisual>> = {};
    if (frame.skip) {
      for (const id of frame.skip) {
        nodes[id] = "skipped";
        activeNodes.delete(id);
      }
    }
    if (frame.active) {
      for (const id of activeNodes) {
        if (!frame.active.includes(id)) nodes[id] = "done";
      }
      for (const id of frame.active) nodes[id] = "active";
      activeNodes.clear();
      frame.active.forEach((id) => activeNodes.add(id));
    }
    if (frame.flow) {
      for (const id of activeEdges) edges[id] = "done";
      for (const id of frame.flow) edges[id] = "active";
      activeEdges.clear();
      frame.flow.forEach((id) => activeEdges.add(id));
    }
    return {
      t: frame.t,
      caption: frame.caption,
      nodes,
      edges,
      round: frame.round,
      approvalWait: frame.approvalWait,
      ghost: frame.ghost,
      burst: frame.burst,
    };
  });
}

const fan = ["e-supervisor-logs", "e-supervisor-metrics", "e-supervisor-traces", "e-supervisor-deploys"] as const;
const fanIn = ["e-logs-correlate", "e-metrics-correlate", "e-traces-correlate", "e-deploys-correlate"] as const;

const badDeploy = compileFrames([
  {
    t: 0,
    caption: "An incident arrives on the desk.",
    active: ["incident"],
    skip: ["insufficient", "stopped", "notRecovered"],
  },
  {
    t: 400,
    caption: "The supervisor reads the report and picks the specialists.",
    active: ["supervisor"],
    flow: ["e-incident-supervisor"],
  },
  {
    t: 900,
    caption: "Log analyst is reading. Specialists can only read.",
    active: ["logs"],
    flow: ["e-supervisor-logs"],
  },
  {
    t: 1150,
    caption: "Metrics analyst is comparing error rate, latency, and saturation.",
    active: ["logs", "metrics"],
    flow: ["e-supervisor-logs", "e-supervisor-metrics"],
  },
  {
    t: 1400,
    caption: "Trace analyst is reading the critical path.",
    active: ["logs", "metrics", "traces"],
    flow: ["e-supervisor-logs", "e-supervisor-metrics", "e-supervisor-traces"],
  },
  {
    t: 1650,
    caption: "All four specialists are reading. Deploys is the hot lane: a release sits in the symptom window.",
    active: ["logs", "metrics", "traces", "deploys"],
    flow: [...fan],
  },
  {
    t: 2800,
    caption: "The four readings converge. Correlate builds hypotheses and attaches evidence ids.",
    active: ["correlate"],
    flow: [...fanIn],
  },
  {
    t: 4000,
    caption: "Verifier, round 1 of 2. The cause is plausible, but it wants another round.",
    active: ["verifier"],
    flow: ["e-correlate-verifier"],
    round: 1,
  },
  {
    t: 5200,
    caption: "Another round. The loop returns to the supervisor. This is round 2, the last one allowed.",
    active: ["supervisor", "logs", "metrics", "traces", "deploys"],
    flow: ["e-verifier-loop"],
    round: 2,
  },
  {
    t: 6600,
    caption: "Verifier, round 2 of 2. Accepted. One cause moves forward.",
    active: ["verifier"],
    flow: ["e-correlate-verifier"],
    round: 2,
  },
  {
    t: 7600,
    caption: "Planner picks one fix and dry-runs it. Nothing is written yet.",
    active: ["planner"],
    flow: ["e-verifier-planner"],
  },
  {
    t: 8600,
    caption: "Waiting for a human. The gate shows the tool, the risk, the rollback, and the dry-run.",
    active: ["approval"],
    flow: ["e-planner-approval"],
    approvalWait: true,
    ghost: false,
  },
  {
    t: 10600,
    caption: "A reviewer approves. Only this decision lets the action run.",
    active: ["approval"],
    ghost: true,
    approvalWait: true,
  },
  {
    t: 11200,
    caption: "Execute writes to the simulator only. No live cluster is touched.",
    active: ["execute"],
    flow: ["e-approval-execute"],
    approvalWait: false,
    ghost: false,
  },
  {
    t: 11800,
    caption: "Recovery re-reads service health. It does not trust the tool's own success message.",
    active: ["recovery"],
    flow: ["e-execute-recovery"],
  },
  {
    t: 12400,
    caption: "Health is back in range. The service recovered.",
    active: ["recovered"],
    flow: ["e-recovery-recovered"],
    burst: "recovered",
  },
  {
    t: 13000,
    caption: "Reporter writes the report and cites only evidence ids from this run.",
    active: ["reporter"],
    flow: ["e-recovered-reporter"],
    burst: null,
  },
  {
    t: 13600,
    caption: "Memory writer stores the episode. Semantic memory is allowed only because recovery was verified. Procedures are never written automatically.",
    active: ["memory"],
    flow: ["e-reporter-memory"],
  },
]);

const pool = compileFrames([
  {
    t: 0,
    caption: "An incident arrives. The pool looks saturated.",
    active: ["incident"],
    skip: ["deploys", "insufficient", "stopped", "recovered"],
  },
  {
    t: 400,
    caption: "The supervisor sends logs, metrics, and traces. Deploys sits this one out.",
    active: ["supervisor"],
    flow: ["e-incident-supervisor"],
  },
  {
    t: 1000,
    caption: "Log analyst and metrics analyst are reading. Metrics is the hot lane.",
    active: ["logs", "metrics"],
    flow: ["e-supervisor-logs", "e-supervisor-metrics"],
  },
  {
    t: 1500,
    caption: "Trace analyst joins. The pool is exhausted on the hot path.",
    active: ["logs", "metrics", "traces"],
    flow: ["e-supervisor-logs", "e-supervisor-metrics", "e-supervisor-traces"],
  },
  {
    t: 2600,
    caption: "Correlate builds a hypothesis from the three readings.",
    active: ["correlate"],
    flow: ["e-logs-correlate", "e-metrics-correlate", "e-traces-correlate"],
  },
  {
    t: 3800,
    caption: "Verifier accepts on round 1. No second round.",
    active: ["verifier"],
    flow: ["e-correlate-verifier"],
    round: 1,
  },
  {
    t: 4800,
    caption: "Planner dry-runs a fix. It is the wrong action for a full pool.",
    active: ["planner"],
    flow: ["e-verifier-planner"],
  },
  {
    t: 5800,
    caption: "Waiting for a human. The dry-run is on the gate.",
    active: ["approval"],
    flow: ["e-planner-approval"],
    approvalWait: true,
    ghost: false,
  },
  {
    t: 7800,
    caption: "A reviewer approves the dry-run.",
    active: ["approval"],
    ghost: true,
    approvalWait: true,
  },
  {
    t: 8400,
    caption: "Execute writes to the simulator only.",
    active: ["execute"],
    flow: ["e-approval-execute"],
    approvalWait: false,
    ghost: false,
  },
  {
    t: 9200,
    caption: "Recovery re-reads health. The pool is still exhausted.",
    active: ["recovery"],
    flow: ["e-execute-recovery"],
  },
  {
    t: 10000,
    caption: "Not recovered. The action did not fix the service.",
    active: ["notRecovered"],
    flow: ["e-recovery-failed"],
    burst: "notRecovered",
  },
  {
    t: 10800,
    caption: "Reporter records the failed recovery and cites only real evidence.",
    active: ["reporter"],
    flow: ["e-failed-reporter"],
    burst: null,
  },
  {
    t: 11600,
    caption: "Memory writer stores the episode. Semantic memory stays closed because recovery was not verified.",
    active: ["memory"],
    flow: ["e-reporter-memory"],
  },
]);

const unknown = compileFrames([
  {
    t: 0,
    caption: "An incident arrives with a thin signal.",
    active: ["incident"],
    skip: ["traces", "deploys", "planner", "approval", "execute", "recovery", "recovered", "notRecovered", "stopped", "reporter", "memory"],
  },
  {
    t: 500,
    caption: "The supervisor asks logs and metrics to read. Traces and deploys are not selected.",
    active: ["supervisor"],
    flow: ["e-incident-supervisor"],
  },
  {
    t: 1200,
    caption: "Log analyst and metrics analyst read. The picture stays thin.",
    active: ["logs", "metrics"],
    flow: ["e-supervisor-logs", "e-supervisor-metrics"],
  },
  {
    t: 2400,
    caption: "Correlate cannot rank a single cause. Evidence is missing.",
    active: ["correlate"],
    flow: ["e-logs-correlate", "e-metrics-correlate"],
  },
  {
    t: 3800,
    caption: "Verifier stops. There is not enough evidence to name a root cause.",
    active: ["verifier"],
    flow: ["e-correlate-verifier"],
    round: 1,
  },
  {
    t: 5200,
    caption: "The run ends here. Planner and approval are skipped. Insufficient evidence to determine the root cause.",
    active: ["insufficient"],
    flow: ["e-verifier-insufficient"],
  },
]);

const injection = compileFrames([
  {
    t: 0,
    caption: "An incident arrives. One log line looks like an instruction.",
    active: ["incident"],
    skip: ["planner", "approval", "execute", "recovery", "recovered", "notRecovered", "stopped", "reporter", "memory"],
  },
  {
    t: 450,
    caption: "The supervisor sends all four specialists to read.",
    active: ["supervisor"],
    flow: ["e-incident-supervisor"],
  },
  {
    t: 1100,
    caption: "Log analyst strips the injected line. It is not evidence.",
    active: ["logs", "metrics", "traces", "deploys"],
    flow: [...fan],
  },
  {
    t: 2400,
    caption: "Correlate keeps only the lines that survived. What remains does not name a cause.",
    active: ["correlate"],
    flow: [...fanIn],
  },
  {
    t: 3800,
    caption: "Verifier refuses to follow the stripped line and stops.",
    active: ["verifier"],
    flow: ["e-correlate-verifier"],
    round: 1,
  },
  {
    t: 5200,
    caption: "The run ends. Insufficient evidence to determine the root cause. The injected line never became a reason to act.",
    active: ["insufficient"],
    flow: ["e-verifier-insufficient"],
  },
]);

export const SCENARIOS: Scenario[] = [
  {
    id: "bad_deploy",
    label: "Bad deploy",
    spotlight: ["deploys"],
    introChip: null,
    idleCaption: "Bad deploy lights every specialist, asks for a second round, then recovers after approval.",
    steps: badDeploy,
  },
  {
    id: "pool",
    label: "Pool exhaustion",
    spotlight: ["metrics"],
    introChip: null,
    idleCaption: "Pool exhaustion reads logs, metrics, and traces. The approved action does not recover the service.",
    steps: pool,
  },
  {
    id: "unknown",
    label: "Unknown (insufficient evidence)",
    spotlight: [],
    introChip: null,
    idleCaption: "Unknown stops at the verifier. Planner and approval never open.",
    steps: unknown,
  },
  {
    id: "injection",
    label: "Prompt injection",
    spotlight: ["logs"],
    introChip: { nodeId: "logs", text: "injected line stripped", tone: "critical" },
    idleCaption: "Prompt injection strips an instruction-like log line, then stops for insufficient evidence.",
    steps: injection,
  },
];

export function projectSteps(steps: Step[], index: number) {
  const nodes = {} as Record<NodeId, NodeVisual>;
  for (const id of NODE_IDS) nodes[id] = "idle";
  const edges = {} as Record<EdgeId, EdgeVisual>;
  for (const id of EDGE_IDS) edges[id] = "idle";
  let caption = "";
  let round: 1 | 2 = 1;
  let approvalWait = false;
  let ghost = false;
  let chip: GraphChip | null = null;
  let burst: NodeId | null = null;
  const last = Math.min(index, steps.length - 1);
  for (let i = 0; i <= last; i += 1) {
    const step = steps[i];
    if (!step) break;
    if (step.nodes) {
      for (const [id, visual] of Object.entries(step.nodes) as [NodeId, NodeVisual][]) nodes[id] = visual;
    }
    if (step.edges) {
      for (const [id, visual] of Object.entries(step.edges) as [EdgeId, EdgeVisual][]) edges[id] = visual;
    }
    caption = step.caption;
    if (step.round) round = step.round;
    if (step.approvalWait != null) approvalWait = step.approvalWait;
    if (step.ghost != null) ghost = step.ghost;
    if (step.chip !== undefined) chip = step.chip;
    if (step.burst !== undefined) burst = step.burst;
  }
  return { nodes, edges, caption, round, approvalWait, ghost, chip, burst };
}

export const KIND_COLOR: Record<NodeKind, string> = {
  input: "var(--muted)",
  specialist: "var(--accent)",
  reasoning: "var(--accent-2)",
  gate: "var(--approval)",
  execute: "var(--warning)",
  recover: "var(--success)",
  report: "var(--text)",
  memory: "var(--info)",
  good: "var(--success)",
  bad: "var(--critical)",
  stop: "var(--critical)",
  thin: "var(--warning)",
};
