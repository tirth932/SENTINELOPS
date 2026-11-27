"use client";

import { useQuery } from "@tanstack/react-query";
import { HelpCircle, Info, Plus, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { ActivityFeed } from "@/components/app/command-center/ActivityFeed";
import { AttentionCard } from "@/components/app/command-center/AttentionCard";
import { EvalSnapshot } from "@/components/app/command-center/EvalSnapshot";
import { KpiRow } from "@/components/app/command-center/KpiTile";
import { LatestInvestigations } from "@/components/app/command-center/LatestInvestigations";
import { LiveRuns } from "@/components/app/command-center/LiveRuns";
import { MemorySnapshot } from "@/components/app/command-center/MemorySnapshot";
import { QuickStart } from "@/components/app/command-center/QuickStart";
import { StatusDonut } from "@/components/app/command-center/StatusDonut";
import { useTour } from "@/components/app/tour";
import { useSimBanner } from "@/components/app/shell";
import { Button, ErrorState, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { getAttentionItems, relativeAge } from "@/lib/command-center";
import { commandCopy } from "@/lib/copy/command-center";
import type { Dashboard, MemoryItem } from "@/lib/types";

type ActivityItem = { id: string; incident_id: string; kind: string; created_at: string };
type EvalRun = { passed: number; total: number; started_at: string | null; status: string };

export default function DashboardPage() {
  const [help, setHelp] = useState(false);
  const banner = useSimBanner();
  const tour = useTour();
  const query = useQuery({ queryKey: ["dashboard"], queryFn: () => api<Dashboard>("/dashboard") });
  const activity = useQuery({ queryKey: ["agent-activity"], queryFn: () => api<{ items: ActivityItem[] }>("/activity") });
  const memory = useQuery({ queryKey: ["memory", "", "", ""], queryFn: () => api<{ items: MemoryItem[] }>("/memory") });
  const evals = useQuery({ queryKey: ["evals"], queryFn: () => api<{ items: EvalRun[] }>("/evaluations/runs") });

  if (query.isLoading) return <DashboardSkeleton />;
  if (query.isError || !query.data) {
    return <ErrorState message={query.error instanceof ApiError ? query.error.message : "Dashboard failed to load"} onRetry={() => void query.refetch()} />;
  }

  const data = query.data;
  const attention = getAttentionItems(data.incidents, data.counts.pending_approvals);
  const updated = query.dataUpdatedAt ? relativeAge(new Date(query.dataUpdatedAt).toISOString()) : commandCopy.justNow;
  const memoryCounts = memory.data
    ? {
        episodic: memory.data.items.filter((item) => item.type === "episodic").length,
        semantic: memory.data.items.filter((item) => item.type === "semantic").length,
        procedural: memory.data.items.filter((item) => item.type === "procedural").length,
      }
    : null;
  const latestEval = evals.data?.items.find((item) => item.total > 0) ?? null;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <h1 className="text-3xl font-semibold tracking-[-0.03em]">{commandCopy.title}</h1>
          <p className="mt-2 flex items-center gap-2 text-sm text-muted">
            {commandCopy.subtitle}
            <button
              type="button"
              className="rounded-full p-1 text-muted hover:bg-elevated hover:text-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]"
              aria-label={commandCopy.helpTitle}
              aria-expanded={help}
              onClick={() => setHelp((value) => !value)}
            >
              <HelpCircle size={16} />
            </button>
          </p>
          {help ? (
            <ul className="mt-3 max-w-xl space-y-2 rounded-2xl border border-border bg-card p-3 text-sm">
              {commandCopy.help.map((item) => (
                <li key={item.label}>
                  <span className="font-medium">{item.label}. </span>
                  <span className="text-muted">{item.body}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-xs text-muted">
            {commandCopy.updated} · {updated || commandCopy.justNow}
          </p>
          <button
            type="button"
            className="rounded-lg border border-border p-2 text-muted hover:bg-elevated hover:text-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]"
            aria-label={commandCopy.refresh}
            onClick={() => void query.refetch()}
          >
            <RefreshCw size={16} className={query.isFetching ? "animate-spin" : ""} />
          </button>
          <Button asChild>
            <Link href="/investigations/new">
              <Plus size={16} />
              {commandCopy.newInvestigation}
            </Link>
          </Button>
        </div>
      </header>
      {banner.visible ? (
        <div className="flex items-start gap-3 rounded-2xl border border-info/40 bg-info/10 px-4 py-3 text-sm" role="status">
          <Info size={16} className="mt-0.5 shrink-0 text-info" />
          <p className="flex-1">{commandCopy.notice}</p>
          <button type="button" className="text-xs font-medium text-muted underline" onClick={banner.dismiss}>
            {commandCopy.dismiss}
          </button>
        </div>
      ) : null}
      <AttentionCard items={attention} />
      <KpiRow counts={data.counts} mttr={data.mttr_seconds} />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <LatestInvestigations incidents={data.incidents} />
        </div>
        <div className="flex flex-col gap-4 xl:col-span-4">
          <StatusDonut incidents={data.incidents} />
          <LiveRuns incidents={data.incidents} activeRuns={data.counts.active_runs} />
          <QuickStart incidents={data.incidents} resolved={data.counts.resolved} onStart={tour.replay} />
        </div>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <ActivityFeed
          items={activity.data?.items}
          loading={activity.isLoading}
          error={activity.isError}
          onRetry={() => void activity.refetch()}
        />
        <MemorySnapshot
          counts={memoryCounts}
          loading={memory.isLoading}
          error={memory.isError}
          onRetry={() => void memory.refetch()}
        />
        <EvalSnapshot
          latest={latestEval}
          loading={evals.isLoading}
          error={evals.isError}
          onRetry={() => void evals.refetch()}
        />
      </div>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-16" />
      <Skeleton className="h-28" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {Array.from({ length: 6 }, (_, index) => (
          <Skeleton key={index} className="h-36" />
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <Skeleton className="h-80 xl:col-span-8" />
        <Skeleton className="h-80 xl:col-span-4" />
      </div>
    </div>
  );
}
