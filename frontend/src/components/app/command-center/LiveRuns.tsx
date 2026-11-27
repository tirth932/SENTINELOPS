"use client";

import Link from "next/link";
import { relativeAge, stageProgress } from "@/lib/command-center";
import { commandCopy } from "@/lib/copy/command-center";
import { lookupStatus } from "@/lib/copy";
import type { IncidentBrief } from "@/lib/types";

const LIVE = new Set(["queued", "running", "investigating", "remediating", "verifying_recovery", "awaiting_approval"]);

export function LiveRuns({ incidents, activeRuns }: { incidents: IncidentBrief[]; activeRuns: number }) {
  const rows = incidents.filter((item) => LIVE.has(item.status)).slice(0, 3);
  return (
    <section className="rounded-3xl border border-border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)]" aria-live="polite">
      <h2 className="text-sm font-semibold">{commandCopy.runsTitle}</h2>
      {activeRuns === 0 && rows.length === 0 ? <p className="mt-3 text-sm text-muted">{commandCopy.noRuns}</p> : null}
      {rows.length === 0 && activeRuns > 0 ? (
        <p className="mt-3 text-sm text-muted">
          {activeRuns} {commandCopy.runsBusy}{" "}
          <Link href="/activity" className="text-accent">
            {commandCopy.watch}
          </Link>
        </p>
      ) : null}
      <ul className="mt-3 space-y-3">
        {rows.map((item) => {
          const progress = stageProgress(item.status);
          return (
            <li key={item.id} className="rounded-2xl border border-border p-3">
              <p className="text-sm font-medium">{item.title}</p>
              <p className="mt-1 text-xs leading-5 text-muted">{lookupStatus(item.status).meaning}</p>
              <div className="mt-2 flex gap-1" aria-hidden>
                {Array.from({ length: progress.total }, (_, index) => (
                  <span key={index} className={`h-1.5 flex-1 rounded-full ${index <= progress.index ? "bg-accent" : "bg-elevated"}`} />
                ))}
              </div>
              <div className="mt-2 flex items-center justify-between text-[11px] text-muted">
                <span>{relativeAge(item.detected_at)}</span>
                <Link href={`/incidents/${item.id}`} className="font-medium text-accent">
                  {commandCopy.watch}
                </Link>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
