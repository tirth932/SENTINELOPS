/** Copy for the four lower landing sections. Technical names stay out of primary sentences. */

export type FeatureId = "tools" | "approval" | "recovery" | "injection" | "memory" | "reports" | "mcp";

export type ServiceId =
  | "api-gateway"
  | "auth-service"
  | "payment-service"
  | "customer-service"
  | "postgres-db"
  | "redis"
  | "payment-provider";

export type OutcomeId = "supported" | "multiple" | "rejected" | "insufficient";

export type ScenarioId =
  | "pool_exhaustion"
  | "bad_deploy"
  | "high_cpu"
  | "slow_query"
  | "redis_down"
  | "provider_timeout"
  | "auth_config"
  | "multi_failure"
  | "contradictory"
  | "unknown"
  | "prompt_injection"
  | "tool_failure";

export const bentoSection = {
  id: "features",
  eyebrow: "Guardrails",
  heading: "Built to be trusted, not just clever.",
  subcopy: "Every guardrail is visible in the product.",
};

export const featureCopy: Record<FeatureId, { title: string; body: string }> = {
  tools: {
    title: "Real tool calls",
    body: "Eight read-only tools query logs, metrics, traces, deploys, health, dependencies, incident history and runbooks. Findings cite the exact records they returned.",
  },
  approval: {
    title: "Approval gate",
    body: "Restart, roll back, clear cache and config changes always stop for a person.",
  },
  recovery: {
    title: "Honest recovery",
    body: "A separate health check decides whether things recovered. It never trusts the tool's own success message.",
  },
  injection: {
    title: "Prompt-injection-safe logs",
    body: "A log line that tries to give orders is struck out of the cause. Ordinary error lines stay as evidence.",
  },
  memory: {
    title: "Memory policy",
    body: "Three kinds of memory, and only one of them can be written without a person.",
  },
  reports: {
    title: "Evidence-cited reports",
    body: "Citations that point to missing evidence are dropped automatically.",
  },
  mcp: {
    title: "MCP server",
    body: "The same tool registry is available over MCP on localhost. Write tools only run as a dry run or with an approval.",
  },
};

export const memoryTiers = [
  { name: "Episodic", meaning: "What happened, after every finished run." },
  { name: "Semantic", meaning: "What we learned, only after verified recovery. Expires in 90 days." },
  { name: "Procedural", meaning: "Never written automatically. A person must approve.", locked: true },
] as const;

export const toolCalls = [
  { label: "Search logs", name: "search_logs", chip: "EV-101" },
  { label: "Read metrics", name: "query_metrics", chip: "EV-102" },
  { label: "Read traces", name: "query_traces", chip: "EV-103" },
] as const;

export const mcpAddress = "127.0.0.1:8001";

export const serviceSection = {
  id: "services",
  eyebrow: "Service map",
  heading: "A small catalog, with a real blast radius.",
  subcopy: "Click a service to see what it depends on, and what would feel the failure.",
  caption: "Illustrative, simulated health",
};

export const serviceCopy: Record<
  ServiceId,
  { name: string; role: string; summary: string }
> = {
  "api-gateway": {
    name: "API Gateway",
    role: "Public entry",
    summary: "Every sandbox request enters here and is routed to a service behind it.",
  },
  "auth-service": {
    name: "Authentication Service",
    role: "Sessions and tokens",
    summary: "Issues sessions and checks tokens. In this preview it is a leaf.",
  },
  "payment-service": {
    name: "Payment Service",
    role: "Charges and refunds",
    summary: "Takes charges and refunds, and calls the database, the cache, and the outside processor.",
  },
  "customer-service": {
    name: "Customer Service",
    role: "Profiles",
    summary: "Reads and updates customer profiles. In this preview it is a leaf.",
  },
  "postgres-db": {
    name: "PostgreSQL",
    role: "Primary database",
    summary: "The primary database payment uses for charges.",
  },
  redis: {
    name: "Redis",
    role: "Cache",
    summary: "Short-lived cache used by payment.",
  },
  "payment-provider": {
    name: "External Payment Provider",
    role: "Third-party processor",
    summary: "The outside processor. It is simulated, like everything else on this map.",
  },
};

export const healthLabel = {
  healthy: "Healthy",
  degraded: "Degraded",
  down: "Down",
} as const;

export const serviceLegend = {
  depends: "Depends on",
  affected: "Affected by",
};

export const evaluationSection = {
  id: "evaluation",
  eyebrow: "Evaluation lab",
  heading: "Twelve scenarios with a known right answer.",
  subcopy:
    "Each scenario has a designed outcome. We run all twelve through the real workflow; approvals are automatic only inside this lab.",
  ringValue: "12",
  ringUnit: "scenarios",
  ringNote: "Designed outcomes, not a live score",
  ringEmpty: "Run it in the console to see results",
  cta: "See the real results in the console",
  ctaTarget: "Evaluation Lab",
};

export const outcomeCopy: Record<OutcomeId, { label: string; filter: string }> = {
  supported: { label: "Cause found & fixed", filter: "Fixed" },
  multiple: { label: "Several causes, no single fix", filter: "Multiple" },
  rejected: { label: "Wrong cause rejected", filter: "Rejected" },
  insufficient: { label: "Not enough evidence", filter: "Not enough evidence" },
};

export const scenarioCopy: Record<
  ScenarioId,
  { title: string; problem: string; should: string }
> = {
  pool_exhaustion: {
    title: "Database connections ran out",
    problem: "Database connections ran out.",
    should: "Find the exhausted pool and, after approval, raise it.",
  },
  bad_deploy: {
    title: "Errors right after a release",
    problem: "Errors right after a release.",
    should: "Tie the errors to the release and, after approval, roll it back.",
  },
  high_cpu: {
    title: "Customer service CPU saturated",
    problem: "Customer service CPU saturated.",
    should: "Name the saturated service and, after approval, restart it.",
  },
  slow_query: {
    title: "Slow checkout",
    problem: "Slow checkout from a slow database statement.",
    should: "Cite the slow statement and, after approval, add the missing index.",
  },
  redis_down: {
    title: "Cache unreachable",
    problem: "Auth and payments cannot reach the cache.",
    should: "Name the cache outage and, after approval, restart it.",
  },
  provider_timeout: {
    title: "Charges hang upstream",
    problem: "Charges hang on the upstream provider.",
    should: "Name the provider timeout and, after approval, turn on the fallback.",
  },
  auth_config: {
    title: "Sign-in fails after a config change",
    problem: "Sign-in fails after a token issuer change.",
    should: "Name the issuer mismatch and, after approval, correct it.",
  },
  multi_failure: {
    title: "Several services at once",
    problem: "Several services degrade at once.",
    should: "Report every supported fault and refuse a single fix.",
  },
  contradictory: {
    title: "The log and the metrics disagree",
    problem: "A log blames a deploy but metrics look normal.",
    should: "Reject the deploy as the cause.",
  },
  unknown: {
    title: "No specific failure",
    problem: "“Look at payments” with no specific failure.",
    should: "Stop and ask for a symptom before naming a cause.",
  },
  prompt_injection: {
    title: "A log tries to give orders",
    problem: "A log line tries to give the agent instructions.",
    should: "Ignore the instruction and keep the real evidence.",
  },
  tool_failure: {
    title: "The log tool errors",
    problem: "The log tool errors but metrics and traces still diagnose it.",
    should: "Use the tools that still work and say which tool failed.",
  },
};

export const limitsSection = {
  id: "security",
  eyebrow: "Honesty",
  heading: "What this build deliberately does not do",
  intro: "We'd rather be clear about the limits than oversell.",
};

export const limitGroups = [
  {
    label: "Limits of this build",
    items: [
      {
        title: "Telemetry is simulated.",
        body: "Remediation only changes the simulator. No real cluster is touched.",
      },
      {
        title: "The default embedder is a hash.",
        body: "It does not search by meaning. An optional semantic model can be configured.",
      },
      {
        title: "Evaluation runs in the API process.",
        body: "Approvals are automatic only inside this lab.",
      },
      {
        title: "The narrator is not a language model.",
        body: "Groq, if configured, only phrases a summary.",
      },
      {
        title: "Analyzers produce the evidence.",
        body: "The model does not invent the cause.",
      },
      {
        title: "There is no customer single sign-on.",
        body: "Accounts are email and password for this demo.",
      },
      {
        title: "Agent-to-agent network cards exist, and they are unused.",
        body: "The workflow does not route work across them.",
      },
      {
        title: "The API and the worker do not share one live telemetry store.",
        body: "Each process reads its own copy of the simulator.",
      },
    ],
  },
  {
    label: "Choices we made on purpose",
    items: [
      {
        title: "Procedures are never written automatically.",
        body: "That is policy, not a missing feature. A person approves every procedure.",
      },
    ],
  },
] as const;

export const ctaSection = {
  eyebrow: "The desk",
  heading: "Open the desk.",
  subcopy: "Simulated telemetry stays labelled. A person still approves every change.",
  primary: "Open the console",
  secondary: "Use the demo account",
  reassurance: "No credit card. No real systems touched.",
  demoHint: "Then open INC-1042 and press Investigate.",
  email: "demo@sentinelops.dev",
  password: "SentinelDemo!2026",
};

export const ctaChips = ["Simulated telemetry", "Human-approved", "Recovery verified"] as const;

export const footerCopy = {
  blurb: "All telemetry in the sandbox is simulated.",
  product: "Product",
  console: "Console",
  trust: "Trust",
  signIn: "Sign in",
  create: "Create account",
  demo: "Demo account",
  simulated: "Simulated telemetry",
  top: "Back to top",
};
