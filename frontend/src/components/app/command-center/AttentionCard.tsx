"use client";

import { AlertTriangle, CheckCircle2, LoaderCircle, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";
import { commandCopy } from "@/lib/copy/command-center";
import type { AttentionItem } from "@/lib/command-center";
import { Button } from "@/components/ui";

const tone = {
  approval: "border-[var(--approval)] text-[var(--approval)]",
  failed: "border-critical text-critical",
  critical: "border-warning text-warning",
  running: "border-info text-info",
} as const;

const icon = {
  approval: ShieldAlert,
  failed: AlertTriangle,
  critical: AlertTriangle,
  running: LoaderCircle,
};

export function AttentionCard({ items }: { items: AttentionItem[] }) {
  const approvals = items.filter((item) => item.kind === "approval").length;
  useEffect(() => {
    const previous = document.title;
    document.title = approvals > 0 ? `(${approvals}) Approval needed · SentinelOps` : "Command Center · SentinelOps";
    return () => {
      document.title = previous;
    };
  }, [approvals]);

  if (items.length === 0) {
    return (
      <section className="rounded-3xl border border-success/30 bg-success/10 p-6" aria-live="polite">
        <CheckCircle2 className="text-success" />
        <h2 className="mt-3 text-xl font-semibold">{commandCopy.caughtUp}</h2>
        <p className="mt-1 text-sm text-[var(--muted)]">{commandCopy.caughtUpBody}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button asChild>
            <Link href="/investigations/new">{commandCopy.start}</Link>
          </Button>
          <Button asChild variant="quiet">
            <Link href="/incidents">{commandCopy.demo}</Link>
          </Button>
        </div>
      </section>
    );
  }

  return (
    <section
      className={`rounded-3xl border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)] sm:p-5 ${approvals > 0 ? "border-[var(--approval)] shadow-[0_0_0_1px_color-mix(in_srgb,var(--approval)_45%,transparent)]" : "border-border"}`}
      aria-live="polite"
    >
      <h2 className="text-lg font-semibold">{commandCopy.attentionTitle}</h2>
      <ul className="mt-3 divide-y divide-border">
        {items.map((item) => {
          const Icon = icon[item.kind];
          return (
            <li key={item.key} className="flex flex-wrap items-center gap-3 py-3">
              <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl border bg-bg/40 ${tone[item.kind]}`}>
                <Icon size={16} className={item.kind === "approval" ? "ll-pulse" : undefined} />
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{item.sentence}</p>
                <p className="mt-0.5 flex flex-wrap gap-2 font-mono text-[11px] text-muted">
                  {item.publicId ? <span>{item.publicId}</span> : null}
                  {item.ageLabel ? <span className="font-sans">{item.ageLabel}</span> : null}
                </p>
              </div>
              <Button asChild size="sm" variant={item.kind === "approval" ? "primary" : "quiet"}>
                <Link href={item.href}>{item.action}</Link>
              </Button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
