import type { LucideIcon } from "lucide-react";
import {
  Cpu,
  Database,
  KeyRound,
  Layers,
  Plug,
  Rocket,
  ShieldAlert,
  Timer,
  Unplug,
  CircleHelp,
  Scale,
  Zap,
} from "lucide-react";
import type { OutcomeId, ScenarioId } from "@/lib/copy/landing";

/** Outcomes match backend/app/evaluation/expectations.py. Do not invent decisions. */
export const scenarios: {
  id: ScenarioId;
  outcome: OutcomeId;
  agents: string[];
  icon: LucideIcon;
}[] = [
  { id: "pool_exhaustion", outcome: "supported", agents: ["Log analyst", "Metrics analyst"], icon: Database },
  { id: "bad_deploy", outcome: "supported", agents: ["Log analyst", "Deployment investigator"], icon: Rocket },
  { id: "high_cpu", outcome: "supported", agents: ["Metrics analyst"], icon: Cpu },
  { id: "slow_query", outcome: "supported", agents: ["Trace analyst"], icon: Timer },
  { id: "redis_down", outcome: "supported", agents: ["Log analyst"], icon: Zap },
  { id: "provider_timeout", outcome: "supported", agents: ["Trace analyst"], icon: Plug },
  { id: "auth_config", outcome: "supported", agents: ["Log analyst"], icon: KeyRound },
  { id: "multi_failure", outcome: "multiple", agents: ["Log analyst", "Metrics analyst"], icon: Layers },
  { id: "contradictory", outcome: "rejected", agents: ["Log analyst", "Deployment investigator"], icon: Scale },
  { id: "unknown", outcome: "insufficient", agents: ["Log analyst"], icon: CircleHelp },
  { id: "prompt_injection", outcome: "insufficient", agents: ["Log analyst"], icon: ShieldAlert },
  { id: "tool_failure", outcome: "supported", agents: ["Metrics analyst", "Trace analyst"], icon: Unplug },
];

export const outcomeTone: Record<OutcomeId, string> = {
  supported: "border-success/50 bg-success/10 text-success",
  multiple: "border-warning/50 bg-warning/10 text-warning",
  rejected: "border-critical/50 bg-critical/10 text-critical",
  insufficient: "border-[var(--ll-border)] bg-[var(--ll-tint)] text-[var(--ll-muted)]",
};
