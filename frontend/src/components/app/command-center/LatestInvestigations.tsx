"use client";

import { AlertTriangle, ArrowDown, ChevronRight, FlaskConical, Minus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { filterIncidents, relativeAge, scenarioLabel, type ListFilter } from "@/lib/command-center";
import { commandCopy } from "@/lib/copy/command-center";
import { lookupStatus } from "@/lib/copy";
import type { IncidentBrief } from "@/lib/types";
import { Hint, StatusPill } from "@/components/ui";
import { cn, severityClass } from "@/lib/utils";

const filters = commandCopy.filters;

export function LatestInvestigations({ incidents }: { incidents: IncidentBrief[] }) {
  const [filter, setFilter] = useState<ListFilter>("all");
  const rows = filterIncidents(incidents, filter).slice(0, 5);
  return (
    <section className="rounded-3xl border border-border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)] sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">{commandCopy.latest}</h2>
        <Link href="/incidents" className="text-sm font-medium text-accent">
          {commandCopy.viewAll}
        </Link>
      </div>
      <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Filter investigations">
        {filters.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={filter === item.id}
            onClick={() => setFilter(item.id)}
            className={cn(
              "rounded-full border px-3 py-1 text-xs font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]",
              filter === item.id ? "border-accent bg-accent/10 text-text" : "border-border text-muted",
            )}
          >
            {item.label}
          </button>
        ))}
      </div>
      {incidents.length === 0 ? (
        <div className="px-2 py-10 text-center">
          <h3 className="font-medium">{commandCopy.emptyLatest}</h3>
          <p className="mx-auto mt-1 max-w-sm text-sm text-muted">{commandCopy.emptyLatestBody}</p>
          <Link href="/incidents" className="mt-4 inline-flex rounded-xl bg-[linear-gradient(135deg,var(--btn-from),var(--btn-to))] px-3 py-2 text-sm text-white">
            {commandCopy.createScenario}
          </Link>
        </div>
      ) : rows.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted">{commandCopy.noFilter}</p>
      ) : (
        <ul className="mt-2 divide-y divide-border">
          {rows.map((item) => (
            <InvestigationRow key={item.id} item={item} />
          ))}
        </ul>
      )}
      {incidents.length > 0 ? (
        <Link href="/incidents" className="mt-3 inline-flex text-sm font-medium text-accent">
          {commandCopy.viewAllLong}
        </Link>
      ) : null}
    </section>
  );
}

function InvestigationRow({ item }: { item: IncidentBrief }) {
  const status = lookupStatus(item.status);
  const scenario = scenarioLabel(item);
  const when = relativeAge(item.detected_at);
  const absolute = item.detected_at ? new Date(item.detected_at).toLocaleString() : "";
  const simulated = item.mode === "sandbox" || item.data_origin === "simulated";
  return (
    <li>
      <div className="group flex items-start gap-3 rounded-xl py-3 focus-within:bg-elevated/60">
        <SeverityMark severity={item.severity} />
        <Link href={`/incidents/${item.id}`} className="min-w-0 flex-1 rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]">
          <span className="line-clamp-2 text-sm font-medium" title={item.title}>
            {item.title}
          </span>
          <span className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-muted">
            <span className="font-mono">{item.public_id}</span>
            {scenario ? <span>{scenario}</span> : null}
            <span title={absolute}>{when}</span>
          </span>
          <span className="mt-2 flex flex-wrap items-center gap-2">
            <StatusPill tone={status.tone === "healthy" ? "healthy" : status.tone === "critical" ? "critical" : status.tone === "approval" ? "approval" : status.tone === "warning" ? "warning" : status.tone === "info" ? "info" : "neutral"}>
              {status.label}
            </StatusPill>
            {item.service ? <span className="rounded-full border border-border px-2 py-0.5 text-[11px]">{item.service}</span> : null}
            {simulated ? (
              <Hint label={commandCopy.simulatedTip}>
                <span className="inline-flex items-center rounded-full border border-border p-1 text-muted" aria-label={commandCopy.simulatedTip}>
                  <FlaskConical size={12} />
                </span>
              </Hint>
            ) : null}
          </span>
        </Link>
        <span className="flex shrink-0 items-center gap-2">
          <Link href={`/incidents/${item.id}`} className="hidden text-xs font-medium text-accent group-hover:inline group-focus-within:inline">
            {item.status === "new" ? commandCopy.investigate : commandCopy.open}
          </Link>
          <ChevronRight size={16} className="text-muted opacity-0 group-hover:opacity-100 group-focus-within:opacity-100" />
        </span>
      </div>
    </li>
  );
}

function SeverityMark({ severity }: { severity: string }) {
  const Icon = severity === "critical" || severity === "high" ? AlertTriangle : severity === "low" ? ArrowDown : Minus;
  const label = severity === "critical" ? "Critical" : severity === "high" ? "High" : severity === "low" ? "Low" : "Medium";
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-lg border px-1.5 py-1 text-[10px] font-semibold uppercase", severityClass(severity))}>
      <Icon size={12} />
      {label}
    </span>
  );
}
