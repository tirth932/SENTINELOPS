"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { PageIntro } from "@/components/app/page-intro";
import { Badge, Card, EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";

type Item = {
  id: string;
  incident_id: string;
  source_type: string;
  content: string;
  simulated: boolean;
  verification_status: string;
};

export default function EvidencePage() {
  const query = useQuery({ queryKey: ["evidence-library"], queryFn: () => api<{ items: Item[] }>("/evidence") });
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">Evidence Library</h1>
        <PageIntro id="evidence" />
      </div>
      {query.isLoading ? <Skeleton className="h-28" /> : null}
      {query.isError ? <ErrorState message="Evidence failed to load" onRetry={() => void query.refetch()} /> : null}
      {query.data?.items.length === 0 ? <EmptyState title="No evidence stored" body="No evidence has been stored yet." /> : null}
      <div className="space-y-3">
        {query.data?.items.map((item) => (
          <Card key={`${item.incident_id}-${item.id}`}>
            <div className="mb-2 flex flex-wrap items-center gap-2 text-xs text-muted">
              <span className="font-mono">{item.id}</span>
              <Badge>{item.source_type}</Badge>
              <Badge>{item.verification_status}</Badge>
              {item.simulated ? <Badge>simulated</Badge> : null}
              <Link href={`/incidents/${item.incident_id}`} className="text-accent">
                Open investigation
              </Link>
            </div>
            <p className="text-sm">{item.content}</p>
          </Card>
        ))}
      </div>
    </div>
  );
}
