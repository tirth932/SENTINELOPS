"use client";

import Link from "next/link";
import { commandCopy } from "@/lib/copy/command-center";
import { relativeAge } from "@/lib/command-center";
import { Button, ErrorState, Skeleton } from "@/components/ui";

export function EvalSnapshot({
  latest,
  loading,
  error,
  onRetry,
}: {
  latest: { passed: number; total: number; started_at?: string | null } | null;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}) {
  return (
    <section className="rounded-3xl border border-border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)]">
      <h2 className="text-sm font-semibold">{commandCopy.evalTitle}</h2>
      {loading ? <Skeleton className="mt-3 h-24" /> : null}
      {error ? <div className="mt-3"><ErrorState message={commandCopy.loadError} onRetry={onRetry} /></div> : null}
      {!loading && !error && !latest ? (
        <Button asChild className="mt-4" size="sm">
          <Link href="/evaluations">{commandCopy.evalEmpty}</Link>
        </Button>
      ) : null}
      {latest ? (
        <div className="mt-3">
          <p className="font-mono text-2xl">
            {latest.passed}/{latest.total}
          </p>
          <p className="text-xs text-muted">
            {commandCopy.evalPassed}
            {latest.started_at ? ` · ${relativeAge(latest.started_at)}` : ""}
          </p>
          <Link href="/evaluations" className="mt-3 inline-block text-sm font-medium text-accent">
            {commandCopy.viewAll}
          </Link>
        </div>
      ) : null}
    </section>
  );
}
