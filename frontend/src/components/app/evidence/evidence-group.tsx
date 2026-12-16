"use client";

import Link from "next/link";
import { useState } from "react";
import { EvidenceCard } from "@/components/app/evidence/evidence-card";
import { evidenceCopy } from "@/lib/copy/evidence";
import type { EvidenceCardModel, EvidenceKind } from "@/lib/evidence/normalize";

const PAGE = 20;

export function EvidenceGroup({
  incidentId,
  title,
  meta,
  items,
  open,
  onToggle,
  selectedId,
  focusedId,
  onOpen,
}: {
  incidentId: string;
  title: string;
  meta: string;
  items: EvidenceCardModel[];
  open: boolean;
  onToggle: () => void;
  selectedId: string;
  focusedId?: string;
  onOpen: (id: string) => void;
}) {
  const [shown, setShown] = useState(PAGE);
  const visible = items.slice(0, shown);
  const breakdown = Object.entries(
    items.reduce<Partial<Record<EvidenceKind, number>>>((counts, item) => {
      counts[item.kind] = (counts[item.kind] ?? 0) + item.count;
      return counts;
    }, {}),
  )
    .map(([kind, count]) => `${count} ${evidenceCopy.kinds[kind as EvidenceKind].toLowerCase()}`)
    .join(" · ");
  return (
    <section className="rounded-3xl border border-border bg-card/40">
      <div className="flex flex-wrap items-center justify-between gap-3 p-4">
        <button type="button" className="min-w-0 text-left" onClick={onToggle} aria-expanded={open}>
          <p className="font-mono text-xs text-muted">{title}</p>
          <p className="text-sm">{meta}</p>
          <p className="text-xs text-muted">{items.length} cards · {breakdown}</p>
        </button>
        {incidentId && incidentId !== "unknown" ? (
          <Link href={`/incidents/${incidentId}`} className="rounded-xl border border-border px-3 py-2 text-sm">{evidenceCopy.openInvestigation}</Link>
        ) : null}
      </div>
      {open ? (
        <div className="grid gap-3 border-t border-border p-4 md:grid-cols-2">
          {visible.map((item) => (
            <EvidenceCard key={item.id} item={item} selected={selectedId === item.id} focused={focusedId === item.id} onOpen={() => onOpen(item.id)} />
          ))}
          {shown < items.length ? (
            <button type="button" className="text-sm text-accent md:col-span-2" onClick={() => setShown((value) => value + PAGE)}>
              {evidenceCopy.showMore(Math.min(PAGE, items.length - shown))}
            </button>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
