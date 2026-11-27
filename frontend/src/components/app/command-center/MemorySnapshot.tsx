"use client";

import Link from "next/link";
import { commandCopy } from "@/lib/copy/command-center";
import { ErrorState, Skeleton } from "@/components/ui";

export function MemorySnapshot({
  counts,
  loading,
  error,
  onRetry,
}: {
  counts: { episodic: number; semantic: number; procedural: number } | null;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}) {
  const rows = [
    { key: "episodic" as const, label: "Episodic" },
    { key: "semantic" as const, label: "Semantic" },
    { key: "procedural" as const, label: "Procedural" },
  ];
  return (
    <section className="rounded-3xl border border-border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)]">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">{commandCopy.memoryTitle}</h2>
        <Link href="/memory" className="text-xs font-medium text-accent">
          {commandCopy.memoryLink}
        </Link>
      </div>
      {loading ? <Skeleton className="mt-3 h-24" /> : null}
      {error ? <div className="mt-3"><ErrorState message={commandCopy.loadError} onRetry={onRetry} /></div> : null}
      {counts ? (
        <ul className="mt-3 space-y-3">
          {rows.map((row) => (
            <li key={row.key}>
              <p className="flex items-baseline justify-between gap-2">
                <span className="text-sm font-medium">{row.label}</span>
                <span className="font-mono text-sm">{counts[row.key]}</span>
              </p>
              <p className="text-xs leading-5 text-muted">{commandCopy.memoryMeanings[row.key]}</p>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
