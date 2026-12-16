"use client";

import { useEffect, useState } from "react";
import type { EvidenceStats } from "@/lib/evidence/normalize";
import { evidenceCopy } from "@/lib/copy/evidence";

function useCount(value: number) {
  const [shown, setShown] = useState(value);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const start = performance.now();
    let frame = requestAnimationFrame(function tick(now: number) {
      const t = Math.min(1, (now - start) / 400);
      setShown(Math.round(value * t));
      if (t < 1) frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return shown;
}

function Stat({ label, value, onClick }: { label: string; value: number; onClick: () => void }) {
  const shown = useCount(value);
  return (
    <button type="button" onClick={onClick} className="rounded-2xl border border-border bg-card/70 p-3 text-left">
      <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{shown}</p>
    </button>
  );
}

export function EvidenceOverview({
  stats,
  onTotal,
  onIncidents,
  onSignals,
  onDocuments,
  onUnverified,
}: {
  stats: EvidenceStats;
  onTotal: () => void;
  onIncidents: () => void;
  onSignals: () => void;
  onDocuments: () => void;
  onUnverified: () => void;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      <Stat label={evidenceCopy.total} value={stats.total} onClick={onTotal} />
      <Stat label={evidenceCopy.incidents} value={stats.incidents} onClick={onIncidents} />
      <Stat label={evidenceCopy.signals} value={stats.signals} onClick={onSignals} />
      <Stat label={evidenceCopy.documents} value={stats.documents} onClick={onDocuments} />
      <Stat label={evidenceCopy.needsCheck} value={stats.unverified} onClick={onUnverified} />
    </div>
  );
}
