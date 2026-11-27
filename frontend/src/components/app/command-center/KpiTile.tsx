"use client";

import { useReducedMotion } from "framer-motion";
import { Activity, CheckCircle2, Clock3, ShieldAlert, Siren, Timer } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { commandCopy } from "@/lib/copy/command-center";
import { Hint } from "@/components/ui";
import { formatDuration } from "@/lib/utils";

const tiles = [
  { key: "open", label: "Open incidents", caption: "Still open", href: "/incidents", icon: Siren, spot: "var(--accent)", pulse: false },
  { key: "resolved", label: "Resolved", caption: "Closed investigations", href: "/incidents?status=resolved", icon: CheckCircle2, spot: "var(--success)", pulse: false },
  { key: "critical", label: "Critical", caption: "Open and marked critical", href: "/incidents?severity=critical", icon: Siren, spot: "var(--critical)", pulse: false },
  { key: "runs", label: "Active runs", caption: "Queued or running now", href: "/activity", icon: Activity, spot: "var(--accent-2)", pulse: true },
  { key: "approvals", label: "Pending approvals", caption: "Waiting on a person", href: "/incidents?status=awaiting_approval", icon: ShieldAlert, spot: "var(--approval)", pulse: false },
  { key: "mttr", label: "Mean time to resolve", caption: "Average time to close", href: "/incidents?status=resolved", icon: Timer, spot: "var(--muted)", pulse: false },
] as const;

export function KpiRow({
  counts,
  mttr,
}: {
  counts: { open: number; resolved: number; critical: number; active_runs: number; pending_approvals: number };
  mttr: number | null;
}) {
  const values: Record<(typeof tiles)[number]["key"], number | null> = {
    open: counts.open,
    resolved: counts.resolved,
    critical: counts.critical,
    runs: counts.active_runs,
    approvals: counts.pending_approvals,
    mttr,
  };
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {tiles.map((tile) => (
        <KpiTile key={tile.key} tile={tile} value={values[tile.key]} live={tile.pulse && (values[tile.key] ?? 0) > 0} glow={tile.key === "approvals" && (values[tile.key] ?? 0) > 0} />
      ))}
    </div>
  );
}

function KpiTile({
  tile,
  value,
  live,
  glow,
}: {
  tile: (typeof tiles)[number];
  value: number | null;
  live: boolean;
  glow: boolean;
}) {
  const Icon = tile.icon as LucideIcon;
  const empty = value === 0;
  const missing = tile.key === "mttr" && value == null;
  return (
    <Link
      href={tile.href}
      className={`flex h-full flex-col rounded-2xl border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)] transition-transform hover:-translate-y-0.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)] ${glow ? "border-[var(--approval)]" : "border-border"}`}
    >
      <span className="grid h-9 w-9 place-items-center rounded-xl" style={{ background: `color-mix(in srgb, ${tile.spot} 16%, transparent)`, color: tile.spot }}>
        <Icon size={16} />
      </span>
      <span className="mt-3 text-xs font-medium uppercase tracking-[0.12em] text-muted">{tile.label}</span>
      {missing ? (
        <Hint label={commandCopy.mttrTip}>
          <span className="mt-2 block text-left text-lg font-medium text-muted">{commandCopy.mttrEmpty}</span>
        </Hint>
      ) : tile.key === "mttr" ? (
        <Duration value={value ?? 0} />
      ) : (
        <Count value={value ?? 0} dim={empty} />
      )}
      <span className="mt-1 text-xs leading-5 text-muted">{empty && !missing ? commandCopy.none : tile.caption}</span>
      <span className="mt-auto flex items-center gap-1.5 pt-3 text-[11px] text-muted">
        {live ? <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-2)] ll-pulse" /> : <Clock3 size={12} />}
        {commandCopy.snapshot}
      </span>
    </Link>
  );
}

function Duration({ value }: { value: number }) {
  const shown = useCount(value);
  return <span className="mt-2 font-mono text-3xl tracking-tight">{formatDuration(shown)}</span>;
}

function Count({ value, dim }: { value: number; dim: boolean }) {
  const shown = useCount(value);
  return <span className={`mt-2 font-mono text-3xl tracking-tight ${dim ? "text-muted" : "text-text"}`}>{shown}</span>;
}

function useCount(value: number) {
  const reduced = useReducedMotion();
  const [shown, setShown] = useState(reduced ? value : 0);
  useEffect(() => {
    if (reduced) return;
    const start = performance.now();
    let frame = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / 500);
      setShown(Math.round(value * (1 - (1 - t) ** 3)));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [reduced, value]);
  return reduced ? value : shown;
}
