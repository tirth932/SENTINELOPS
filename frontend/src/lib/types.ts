export type Severity = "low" | "medium" | "high" | "critical";

export type User = {
  id: string;
  email: string;
  name: string;
  organization: string;
  role: string;
};

export type IncidentBrief = {
  id: string;
  public_id: string;
  title: string;
  severity: Severity;
  status: string;
  service: string;
  detected_at: string;
  data_origin: string;
  mode?: string;
  scenario_key: string | null;
};

export type Attachment = {
  id: string;
  filename: string;
  media_type: string;
  size_bytes: number;
  status: string;
  error: string;
};

export type Dashboard = {
  synthetic: boolean;
  synthetic_label: string;
  counts: {
    open: number;
    resolved: number;
    critical: number;
    services: number;
    active_runs: number;
    pending_approvals: number;
  };
  mttr_seconds: number | null;
  incidents: IncidentBrief[];
  services: { key: string; name: string; kind: string; data_origin: string }[];
};

export type Scenario = {
  key: string;
  title: string;
  description: string;
  service: string;
  severity: Severity;
  simulated: boolean;
};

export type Evidence = {
  id: string;
  source_type: string;
  source_ref: string;
  content: string;
  service: string;
  verification_status: string;
  simulated: boolean;
  timestamp: string | null;
  attributes?: {
    parse_status?: string | null;
    parse_error?: string;
    filename?: string;
    event_time?: string | null;
    severity?: string;
    service?: string;
    host?: string;
    trace_id?: string;
    timezone?: string;
    timezone_known?: boolean | null;
    duplicate_of?: string;
    relation?: string;
    lines_seen?: number | null;
    stored_events?: number | null;
    omitted_events?: number | null;
    omit_reasons?: string[];
    truncated?: boolean;
    selection_reason?: string;
  };
};

export type Hypothesis = {
  category: string;
  description: string;
  status: string;
  supporting: string[];
  contradicting: string[];
  missing: string[];
  explanation: string;
  confidence?: string | null;
  rank?: number | null;
  details?: {
    classification?: string;
    assumptions?: string[];
    tests?: string[];
    confirm_if?: string[];
    reject_if?: string[];
    calculation?: Record<string, unknown> | null;
    relation?: string;
    rank_reason?: string;
    hypothesis_id?: string;
    limitation?: string;
    role?: string;
    security_status?: string;
    support_label?: string;
  };
};

export type Recommendation = {
  priority: string;
  description: string;
  rationale?: string;
  expected_outcome?: string;
  risk?: string;
  dependencies?: string;
  approval?: string;
  rollback?: string;
  verification?: string;
  executed?: boolean;
  executable?: boolean;
  complexity?: string;
};

export type IncidentDetail = {
  incident: IncidentBrief & { description: string; summary: string; service_key: string };
  run: {
    id: string;
    status: string;
    model_provider: string;
    model_name: string;
    usage: Record<string, number | boolean | string>;
    error: string;
    started_at: string | null;
    finished_at: string | null;
  } | null;
  tasks: { agent: string; status: string; summary: string; payload?: { duration_ms?: number; timeout?: boolean; error?: string; evidence_considered?: number; finding_count?: number } }[];
  tool_calls: {
    tool: string;
    status: string;
    dry_run: boolean;
    error: string;
    arguments: Record<string, unknown>;
    result: Record<string, unknown>;
  }[];
  evidence: Evidence[];
  hypotheses: Hypothesis[];
  approval: { id: string; status: string; payload: Record<string, unknown> } | null;
  follow_up: { status: string; payload: Record<string, unknown> } | null;
  attachments: Attachment[];
  needs_continuation?: boolean;
  report_status?: "current" | "historical" | "none" | string;
  report: {
    title?: string;
    summary?: string;
    report_note?: string;
    root_cause?: { status?: string; category?: string | null; statement?: string };
    claims?: {
      text: string;
      evidence_ids: string[];
      classification?: string;
      support?: string;
      claim_type?: string;
      verification_status?: string;
      supporting_quotes?: string[];
      missing_evidence?: string[];
    }[];
    remediation?: {
      tool?: string;
      reason?: string;
      risk?: string;
      impact?: string;
      rollback?: string;
      executable?: boolean;
      arguments?: Record<string, unknown>;
      recommendations?: Recommendation[];
      summary?: string;
    };
    approval?: { decision?: string; comment?: string };
    recovery?: { checked?: boolean; recovered?: boolean; summary?: string };
    model_mode?: string;
    narrative?: string;
    injection_detected?: boolean;
    simulated_telemetry?: boolean;
    sections?: Record<string, string>;
    timeline?: { timestamp: string; summary: string; evidence_id: string; timezone?: string; timezone_known?: boolean }[];
    conflicts?: { summary: string; evidence_ids: string[]; possibilities?: string[]; chosen_source?: string | null }[];
    evidence_requests?: { missing: string; why: string; hypothesis: string; artifact: string; time_range?: string }[];
    recommendations?: Recommendation[];
    propagation?: {
      relation: string;
      from_category: string;
      to_category: string;
      from_id: string;
      to_id: string;
      evidence_ids: string[];
      gap_seconds?: number;
      limit: string;
      basis?: string;
      established?: boolean;
      missing?: string[];
      alternative?: string;
      contradictions?: string[];
    }[];
    rejected_cycles?: { evidence_ids: string[]; from_category: string; to_category: string; reason: string }[];
    previous_conclusion?: { category?: string; current_category?: string; note?: string };
    fingerprint?: { value?: string; rules_version?: string; parser_version?: string; support_label?: string };
    selection?: {
      examined?: number;
      stored?: number;
      omitted?: number;
      duplicate_copies_omitted?: number;
      reasons?: string[];
    };
    processing?: {
      source_lines?: number;
      lines_examined?: number;
      lines_not_examined?: number;
      processing_status?: string;
    };
    evidence_delta?: {
      available?: boolean;
      reason?: string;
      new_ids?: string[];
      missing_ids?: string[];
      leading_category_changed?: boolean;
      previous_category?: string | null;
      current_category?: string | null;
      previous_support_label?: string;
      current_support_label?: string;
    };
    timeline_reading?: string[];
    diagnostics?: {
      name: string;
      objective: string;
      required_evidence: string;
      confirms?: string[];
      rejects?: string[];
      inconclusive?: string;
      supports_if?: string;
      rejects_if?: string;
      expected_observation?: string;
      priority?: string;
      effort?: string;
      risk?: string;
      read_only?: boolean;
      executable?: boolean;
      permission?: string;
      why?: string;
    }[];
    quality?: {
      filename?: string;
      parse_status?: string;
      kind?: string;
      duplicate_rows?: number;
      omitted_events?: number;
      limitation?: string;
    }[];
  };
  events: { seq: number; kind: string; message: string; payload: Record<string, unknown>; created_at: string }[];
};

export type MemoryItem = {
  id: string;
  type: string;
  status: string;
  title: string;
  content: string;
  outcome: string | null;
  source_incident_id: string | null;
  created_at: string | null;
  expires_at: string | null;
  provenance: Record<string, unknown>;
  simulated: boolean;
};

export type ServiceMap = {
  synthetic: boolean;
  services: { id: string; key: string; name: string; kind: string; description: string }[];
  dependencies: { upstream: string; downstream: string }[];
};

export type HealthMap = {
  simulated: boolean;
  scenario_key: string;
  focus: string | null;
  blast_radius: string[];
  recovered: boolean;
  services: { service: string; status: string; error_rate: number; latency_ms_p95: number; message: string }[];
};
