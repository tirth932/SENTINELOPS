"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { PageIntro } from "@/components/app/page-intro";
import { Card, EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { lookupEvent } from "@/lib/copy";

type Item = { id: string; incident_id: string; kind: string; message: string; created_at: string };

export default function ActivityPage() {
  const query = useQuery({
    queryKey: ["agent-activity"],
    queryFn: () => api<{ items: Item[] }>("/activity"),
  });
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">Agent Activity</h1>
        <PageIntro id="activity" />
      </div>
      {query.isLoading ? <Skeleton className="h-28" /> : null}
      {query.isError ? <ErrorState message="Activity failed to load" onRetry={() => void query.refetch()} /> : null}
      {query.data?.items.length === 0 ? <EmptyState title="No agent events yet" body="No agent events yet." /> : null}
      <ol className="space-y-3 border-l border-border pl-4">
        {query.data?.items.map((item) => (
          <li key={item.id}>
            <Card>
              <p className="text-sm font-medium">{lookupEvent(item.kind).title}</p>
              <p className="mt-1 text-sm text-muted">{lookupEvent(item.kind).sentence}</p>
              <p className="mt-1 font-mono text-[11px] text-muted">{new Date(item.created_at).toLocaleString()}</p>
              <Link href={`/incidents/${item.incident_id}`} className="mt-2 inline-block text-sm text-accent">
                Open investigation
              </Link>
            </Card>
          </li>
        ))}
      </ol>
    </div>
  );
}
