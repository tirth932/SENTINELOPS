"use client";

import { motion } from "framer-motion";
import {
  Activity,
  Ban,
  CircleCheck,
  CircleX,
  ClipboardList,
  Combine,
  Database,
  FileText,
  GitBranch,
  HeartPulse,
  Info,
  Lock,
  Network,
  Play,
  Rocket,
  ScrollText,
  ShieldCheck,
  Siren,
  UserCheck,
  type LucideIcon,
} from "lucide-react";
import type { Box, GraphChip, IconName, NodeDef, NodeVisual } from "@/components/landing/agent-graph/config";
import { KIND_COLOR } from "@/components/landing/agent-graph/config";
import { cn } from "@/lib/utils";

const ICONS: Record<IconName, LucideIcon> = {
  Siren,
  Network,
  ScrollText,
  Activity,
  GitBranch,
  Rocket,
  Combine,
  ShieldCheck,
  ClipboardList,
  Lock,
  Play,
  HeartPulse,
  FileText,
  Database,
  CircleCheck,
  CircleX,
  Ban,
  Info,
};

export function GraphNode({
  node,
  box,
  frame,
  visual,
  selected,
  spotlight,
  reduced,
  pulse,
  waiting,
  chip,
  burst,
  roundLabel,
  onSelect,
  onPreview,
}: {
  node: NodeDef;
  box: Box;
  frame: { width: number; height: number };
  visual: NodeVisual;
  selected: boolean;
  spotlight: boolean;
  reduced: boolean;
  pulse: boolean;
  waiting: boolean;
  chip: GraphChip | null;
  burst: boolean;
  roundLabel: string | null;
  onSelect: (id: NodeDef["id"]) => void;
  onPreview: (id: NodeDef["id"] | null) => void;
}) {
  const Icon = ICONS[node.icon];
  const color = KIND_COLOR[node.kind];
  const longBadge = (node.badge?.length ?? 0) > 12;
  const active = visual === "active";

  return (
    <button
      type="button"
      tabIndex={0}
      aria-pressed={selected}
      aria-label={`${node.title}. ${node.subtitle}`}
      onClick={() => onSelect(node.id)}
      onFocus={() => onSelect(node.id)}
      onPointerEnter={(event) => {
        if (event.pointerType === "mouse") onPreview(node.id);
      }}
      onPointerLeave={(event) => {
        if (event.pointerType === "mouse") onPreview(null);
      }}
      className={cn(
        "absolute text-left outline-none transition-[transform,border-color,opacity] duration-200",
        "hover:-translate-y-0.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]",
        visual === "skipped" && "opacity-40 saturate-50",
        visual === "failed" && "opacity-90",
      )}
      style={{
        left: `${(box.x / frame.width) * 100}%`,
        top: `${(box.y / frame.height) * 100}%`,
        width: `${(box.w / frame.width) * 100}%`,
        height: `${(box.h / frame.height) * 100}%`,
        ["--node" as string]: color,
        borderColor: active || selected || spotlight ? color : "var(--ag-node-border)",
        background: "var(--ag-node)",
        borderWidth: node.kind === "gate" ? 1.5 : 1,
        borderStyle: "solid",
        borderRadius: node.shape === "pill" ? 999 : 16,
        boxShadow: active
          ? `0 0 0 1px ${color}, 0 10px 28px color-mix(in srgb, ${color} 32%, transparent)`
          : "0 1px 0 var(--highlight), 0 10px 22px rgba(11, 18, 32, 0.08)",
        transform: active && !reduced ? "translateY(-1px)" : undefined,
      }}
    >
      {pulse && !reduced ? (
        <>
          <span className="pointer-events-none absolute -inset-1 animate-[agent-pulse_2.2s_ease-out_infinite] rounded-[20px] border-2 border-[var(--approval)]" />
          <span className="pointer-events-none absolute -inset-1 animate-[agent-pulse_2.2s_ease-out_infinite] rounded-[20px] border-2 border-[var(--approval)] [animation-delay:1.1s]" />
        </>
      ) : null}
      {active && !reduced ? (
        <span className="pointer-events-none absolute inset-0 overflow-hidden" style={{ borderRadius: "inherit" }}>
          <span className="absolute inset-y-0 w-1/3 animate-[agent-shimmer_1.5s_ease-in-out_infinite] bg-gradient-to-r from-transparent via-white/40 to-transparent" />
        </span>
      ) : null}
      {burst && !reduced ? (
        <motion.span
          className="pointer-events-none absolute -inset-1 rounded-[18px] border-2 border-success"
          initial={{ opacity: 0.85, scale: 0.92 }}
          animate={{ opacity: 0, scale: 1.18 }}
          transition={{ duration: 0.7, ease: "easeOut" }}
        />
      ) : null}
      <span className={cn("relative flex h-full items-center gap-[0.45em] px-[0.45em]", node.shape === "card" ? "py-[0.3em]" : "px-[0.55em]")}>
        <span className="relative grid h-[2em] w-[2em] shrink-0 place-items-center">
          {active && !reduced ? (
            <svg className="absolute inset-0 h-full w-full animate-[agent-spin_1.15s_linear_infinite]" viewBox="0 0 32 32" aria-hidden>
              <circle cx="16" cy="16" r="14" fill="none" stroke={color} strokeWidth="2" strokeDasharray="20 68" strokeLinecap="round" />
            </svg>
          ) : null}
          <span
            className="grid h-[1.7em] w-[1.7em] place-items-center rounded-[0.45em]"
            style={{ background: `color-mix(in srgb, ${color} 16%, var(--ag-node))`, color }}
          >
            <Icon className="h-[0.95em] w-[0.95em]" strokeWidth={2.1} />
          </span>
        </span>
        <span className={cn("min-w-0 flex-1", node.badge && !longBadge && "pr-[4.6em]")}>
          <span className="flex items-center gap-[0.25em] pr-[0.2em] text-[0.86em] font-semibold leading-tight text-[var(--ag-ink)]">
            <span className="truncate">{node.title}</span>
            {node.kind === "gate" ? <UserCheck className="h-[0.85em] w-[0.85em] shrink-0 text-[var(--approval)]" aria-hidden /> : null}
          </span>
          <span className={cn("mt-[0.15em] block text-[0.72em] leading-snug text-[var(--ag-muted)]", node.shape === "pill" && node.subtitle.length > 42 ? "" : "truncate")}>
            {node.subtitle}
          </span>
          {longBadge && node.badge ? (
            <span className="mt-[0.15em] block text-[0.58em] font-semibold uppercase leading-tight tracking-[0.06em]" style={{ color }}>
              {node.badge}
            </span>
          ) : null}
          {chip ? (
            <span className="mt-[0.15em] inline-flex rounded-full border border-critical/50 bg-critical/10 px-[0.4em] py-[0.15em] text-[0.62em] font-semibold leading-none text-critical">
              {chip.text}
            </span>
          ) : null}
        </span>
      </span>
      {node.badge && !longBadge ? (
        <span
          className="absolute right-[0.35em] top-[0.28em] rounded-full px-[0.4em] py-[0.12em] text-[0.55em] font-semibold uppercase tracking-[0.08em]"
          style={{ color, background: `color-mix(in srgb, ${color} 14%, var(--ag-node))` }}
        >
          {node.badge}
        </span>
      ) : null}
      {roundLabel ? (
        <span className="absolute -top-2 right-2 rounded-full border border-[var(--ag-node-border)] bg-[var(--ag-node)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--accent-2)]">
          {roundLabel}
        </span>
      ) : null}
      {waiting ? (
        <span className="absolute -top-7 left-1/2 z-10 -translate-x-1/2 whitespace-nowrap rounded-full border border-[var(--approval)] bg-[var(--ag-node)] px-2 py-0.5 text-[11px] font-semibold text-[var(--approval)] shadow">
          Waiting for a human…
        </span>
      ) : null}
      {waiting ? (
        <span className="absolute -bottom-2.5 left-1/2 z-10 -translate-x-1/2 rounded-full bg-[var(--approval)] px-2 py-0.5 text-[10px] font-semibold text-white">
          Approve
        </span>
      ) : null}
      {visual === "done" ? (
        <span className="absolute -right-1 -top-1 grid h-4 w-4 place-items-center rounded-full bg-success text-white">
          <CircleCheck size={12} />
        </span>
      ) : null}
      {visual === "failed" ? (
        <span className="absolute -right-1 -top-1 grid h-4 w-4 place-items-center rounded-full bg-critical text-white">
          <CircleX size={12} />
        </span>
      ) : null}
      {spotlight && visual !== "active" ? (
        <span className="pointer-events-none absolute -inset-px rounded-[inherit] ring-2 ring-[var(--node)]" />
      ) : null}
    </button>
  );
}
