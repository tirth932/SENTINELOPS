"use client";

import Link from "next/link";
import { commandCopy } from "@/lib/copy/command-center";
import { lookupEvent } from "@/lib/copy";
import { relativeAge } from "@/lib/command-center";
import { ErrorState, Skeleton } from "@/components/ui";

type ActivityItem = { id: string; incident_id: string; kind: string; created_at: string };

export function ActivityFeed({
  items,
  loading,
  error,
  onRetry,
}: {
  items: ActivityItem[] | undefined;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}) {
  return (
    <section className="rounded-3xl border border-border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)]">
      <h2 className="text-sm font-semibold">{commandCopy.activityTitle}</h2>
      {loading ? <Skeleton className="mt-3 h-24" /> : null}
      {error ? <div className="mt-3"><ErrorState message={commandCopy.loadError} onRetry={onRetry} /></div> : null}
      {!loading && !error && (items?.length ?? 0) === 0 ? <p className="mt-3 text-sm text-muted">{commandCopy.activityEmpty}</p> : null}
      <ul className="mt-3 space-y-3">
        {(items ?? []).slice(0, 5).map((item) => {
          const copy = lookupEvent(item.kind);
          return (
            <li key={item.id}>
              <Link href={`/incidents/${item.incident_id}`} className="block rounded-xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]">
                <span className="text-sm font-medium">{copy.title}</span>
                <span className="mt-0.5 block text-xs leading-5 text-muted">{copy.sentence}</span>
                <span className="mt-1 block text-[11px] text-muted">{relativeAge(item.created_at)}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
