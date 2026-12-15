"use client";

import { Check, Circle, LoaderCircle, Minus, X } from "lucide-react";
import { lookupEvent, lookupTool, relativeTime } from "@/lib/copy";
import type { FlowEvent, FlowSnapshot, StageState } from "@/lib/copy/flow";
import { cn } from "@/lib/utils";

export function InvestigationFlow({
  flow,
  compact = false,
  events = [],
  live = "live",
}: {
  flow: FlowSnapshot;
  compact?: boolean;
  events?: FlowEvent[];
  live?: "connecting" | "live" | "reconnecting" | "paused" | "finished" | "idle";
}) {
  return (
    <div className="space-y-4">
      <ol className={cn("grid w-full gap-2", compact ? "grid-cols-2 sm:grid-cols-5 lg:grid-cols-10" : "grid-cols-2 md:grid-cols-10")}>
        {flow.stages.map((stage, index) => (
          <li key={stage.id} className="min-w-0">
            <div className={cn("flex items-center gap-2 rounded-xl border px-2 py-2", stageClass(stage.state))}>
              <StageMark state={stage.state} />
              <span className="min-w-0">
                <span className="block font-mono text-[10px] text-muted">{String(index + 1).padStart(2, "0")}</span>
                <span className="block truncate text-xs">{stage.label}</span>
              </span>
            </div>
          </li>
        ))}
      </ol>
      <div className="rounded-2xl border border-border bg-card/80 p-4" aria-live="polite">
        <p className="text-xs uppercase tracking-[0.14em] text-muted">Right now</p>
        <p className="mt-1 text-sm leading-6">{flow.now}</p>
        <p className="mt-2 text-sm text-muted">Next: {flow.next}</p>
        {flow.round > 0 ? (
          <p className="mt-2 text-xs text-muted">
            Verifier round {flow.round} of 2
            {flow.verifierDecision ? ` · ${flow.verifierDecision.replaceAll("_", " ")}` : ""}
          </p>
        ) : null}
        <p className="mt-2 text-xs text-muted">{liveLabel(live)}</p>
        {flow.finished && flow.recovered === true ? (
          <p className="mt-3 text-sm text-success">Recovered. Health was read again after the fix, separate from the tool&apos;s own success message.</p>
        ) : null}
        {flow.finished && flow.recovered === false ? (
          <p className="mt-3 text-sm text-critical">Not recovered. The action did not fix the problem. Recovery is checked independently of the tool&apos;s own success message.</p>
        ) : null}
      </div>
      {compact ? null : (
        <>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
            {flow.specialists.map((lane) => (
              <article key={lane.id} className="rounded-2xl border border-border bg-card/70 p-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-medium">{lane.label}</h3>
                  <span className="text-xs text-muted">{laneLabel(lane.state)}</span>
                </div>
                <p className="mt-2 text-xs leading-5 text-muted">{lane.finding || "No finding yet."}</p>
              </article>
            ))}
          </div>
          <EventFeed events={events} />
        </>
      )}
    </div>
  );
}

function StageMark({ state }: { state: StageState }) {
  if (state === "done") return <Check size={14} className="shrink-0 text-success" aria-hidden />;
  if (state === "failed") return <X size={14} className="shrink-0 text-critical" aria-hidden />;
  if (state === "skipped") return <Minus size={14} className="shrink-0 text-muted" aria-hidden />;
  if (state === "active" || state === "waiting") {
    return <LoaderCircle size={14} className="shrink-0 animate-spin text-accent motion-reduce:animate-none" aria-hidden />;
  }
  return <Circle size={14} className="shrink-0 text-muted" aria-hidden />;
}

function stageClass(state: StageState): string {
  if (state === "waiting") return "border-approval/50 bg-approval/10";
  if (state === "active") return "border-accent/50 bg-accent/10";
  if (state === "failed") return "border-critical/40";
  if (state === "done") return "border-success/30";
  return "border-border";
}

function laneLabel(state: string): string {
  if (state === "finished") return "Finished";
  if (state === "working") return "Working";
  if (state === "failed") return "Tool failed";
  return "Not selected";
}

function liveLabel(live: "connecting" | "live" | "reconnecting" | "paused" | "finished" | "idle"): string {
  if (live === "idle") return "Live updates start when you click Investigate.";
  if (live === "connecting") return "Connecting to live updates.";
  if (live === "reconnecting") return "Reconnecting. Saved events are still shown.";
  if (live === "paused") return "Paused for you.";
  if (live === "finished") return "This run is finished.";
  return "Live";
}

export function EventFeed({ events }: { events: FlowEvent[] }) {
  const rows = [...events].sort((a, b) => (b.seq ?? 0) - (a.seq ?? 0));
  if (rows.length === 0) {
    return <p className="text-sm text-muted">No events yet. They appear here as soon as the run starts.</p>;
  }
  return (
    <ol className="space-y-2" aria-live="polite">
      {rows.map((event) => {
        const copy = lookupEvent(event.kind);
        const tool = typeof event.payload?.tool === "string" ? lookupTool(event.payload.tool) : null;
        return (
          <li key={`${event.seq}-${event.kind}`} className="rounded-xl border border-border px-3 py-2">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="text-sm font-medium">{copy.title}</p>
              <time className="font-mono text-[11px] text-muted" dateTime={event.created_at} title={event.created_at}>
                {relativeTime(event.created_at)}
              </time>
            </div>
            <p className="text-sm text-muted">{copy.sentence}</p>
            <details className="mt-1 text-xs text-muted">
              <summary>Show details</summary>
              <p className="mt-1 font-mono">{tool ? `${tool.name} · ${event.payload?.tool}` : event.kind}</p>
              {event.message ? <p className="mt-1">{event.message}</p> : null}
            </details>
          </li>
        );
      })}
    </ol>
  );
}
