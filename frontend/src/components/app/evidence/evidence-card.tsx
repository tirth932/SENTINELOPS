"use client";

import { Activity, FileJson, FileText, GitBranch, Rocket, ScrollText, StickyNote } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";
import { evidenceCopy } from "@/lib/copy/evidence";
import type { EvidenceCardModel, EvidenceKind } from "@/lib/evidence/normalize";
import { relativeTime } from "@/lib/copy";
import { cn } from "@/lib/utils";

const icons: Record<EvidenceKind, typeof ScrollText> = {
  log: ScrollText,
  metric: Activity,
  trace: GitBranch,
  deploy: Rocket,
  report: FileText,
  document: FileJson,
  note: StickyNote,
};

function rail(level?: string): string {
  if (level === "ERROR" || level === "CRITICAL" || level === "FATAL") return "border-l-critical";
  if (level === "WARNING") return "border-l-warning";
  if (level) return "border-l-muted";
  return "border-l-transparent";
}

async function copy(value: string) {
  try {
    await navigator.clipboard.writeText(value);
    toast.success(evidenceCopy.copied);
  } catch {
    toast.error(evidenceCopy.copyFailed);
  }
}

export function EvidenceCard({
  item,
  selected,
  focused,
  onOpen,
}: {
  item: EvidenceCardModel;
  selected: boolean;
  focused?: boolean;
  onOpen: () => void;
}) {
  const Icon = icons[item.kind];
  const label = `${item.shortId}, ${evidenceCopy.kinds[item.kind]}, ${item.title}`;
  return (
    <article id={`evidence-${item.id}`} className={cn("group relative rounded-2xl border border-border bg-card/80 p-3 shadow-[inset_0_1px_0_var(--highlight)] motion-safe:animate-[word-rise_240ms_ease-out]", selected && "border-accent", focused && "ring-2 ring-[var(--ring)]", "border-l-4", rail(item.level))}>
      <button type="button" className="block w-full rounded-xl text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]" aria-label={label} onClick={onOpen}>
        <div className="flex items-start gap-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-elevated text-muted">
            <Icon size={16} />
          </span>
          <span className="min-w-0 flex-1">
            <span className="flex items-center gap-2">
              <span className="truncate text-sm font-medium">{item.title}</span>
              <span className="shrink-0 rounded-full border border-border px-1.5 font-mono text-[10px]" title={item.id}>
                {item.shortId}
              </span>
              {item.time ? (
                <time className="ml-auto shrink-0 text-[11px] text-muted" dateTime={item.time} title={item.time}>
                  {relativeTime(item.time)}
                </time>
              ) : null}
            </span>
            <span className="mt-1 line-clamp-2 block text-sm leading-5 text-muted">{item.summary}</span>
          </span>
        </div>
      </button>
      <div className="mt-2 flex flex-wrap items-center gap-1.5 pl-12 text-[11px]">
        <span className="rounded-full bg-elevated px-2 py-0.5">{evidenceCopy.kinds[item.kind]}</span>
        {item.level ? <span className="rounded-full bg-elevated px-2 py-0.5">{item.level === "WARNING" ? "Warn" : item.level.charAt(0) + item.level.slice(1).toLowerCase()}</span> : null}
        {item.service ? <span className="rounded-full bg-elevated px-2 py-0.5">{item.service}</span> : null}
        <span className={cn("rounded-full border px-2 py-0.5", item.verified ? "border-success/40 text-success" : "border-warning/40 text-warning")} title={item.verified ? evidenceCopy.verifiedHelp : evidenceCopy.unverifiedHelp}>
          {item.verified ? evidenceCopy.verified : evidenceCopy.unverified}
        </span>
        {item.simulated ? <span className="rounded-full border border-border px-2 py-0.5" title={evidenceCopy.simulatedHelp}>{evidenceCopy.simulated}</span> : null}
        {item.count > 1 ? <span className="rounded-full border border-border px-2 py-0.5">{evidenceCopy.repeated(item.count)}</span> : null}
        {item.seenIn > 1 ? <span className="rounded-full border border-border px-2 py-0.5">{evidenceCopy.seenIn(item.seenIn)}</span> : null}
      </div>
      {item.facts.length ? (
        <div className="mt-2 space-y-1 pl-12">
          <p className="text-xs text-muted">{item.facts.map((fact) => fact.value).join(" · ")}</p>
          {item.facts.some((fact) => fact.ratio) ? (
            <span className="block h-1 max-w-40 overflow-hidden rounded-full bg-elevated" aria-hidden>
              <span className="block h-full bg-warning" style={{ width: `${Math.min(100, ((item.facts.find((fact) => fact.ratio)?.ratio ?? 1) / 5) * 100)}%` }} />
            </span>
          ) : null}
        </div>
      ) : null}
      <div className="mt-2 flex flex-wrap gap-2 pl-12 opacity-100 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
        <button type="button" className="text-xs text-accent" onClick={onOpen}>{evidenceCopy.viewDetails}</button>
        <button type="button" className="text-xs text-muted hover:text-text" onClick={() => void copy(item.id)}>{evidenceCopy.copyId}</button>
        <button type="button" className="text-xs text-muted hover:text-text" onClick={() => void copy(item.raw)}>{evidenceCopy.copyText}</button>
        {item.incidentId ? <Link href={`/incidents/${item.incidentId}`} className="text-xs text-muted hover:text-text">{evidenceCopy.openInvestigation}</Link> : null}
      </div>
    </article>
  );
}
