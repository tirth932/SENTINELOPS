"use client";

import { evidenceCopy } from "@/lib/copy/evidence";

export function FilterChips({
  grouped,
  onGrouped,
  onFlat,
  onExpand,
  onCollapse,
  active,
  onClear,
}: {
  grouped: boolean;
  onGrouped: () => void;
  onFlat: () => void;
  onExpand: () => void;
  onCollapse: () => void;
  active: number;
  onClear: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button type="button" className={grouped ? "rounded-full bg-elevated px-3 py-1 text-xs" : "rounded-full border border-border px-3 py-1 text-xs text-muted"} onClick={onGrouped}>{evidenceCopy.grouped}</button>
      <button type="button" className={!grouped ? "rounded-full bg-elevated px-3 py-1 text-xs" : "rounded-full border border-border px-3 py-1 text-xs text-muted"} onClick={onFlat}>{evidenceCopy.flat}</button>
      {grouped ? (
        <>
          <button type="button" className="text-xs text-accent" onClick={onExpand}>{evidenceCopy.expandAll}</button>
          <button type="button" className="text-xs text-accent" onClick={onCollapse}>{evidenceCopy.collapseAll}</button>
        </>
      ) : null}
      {active ? <button type="button" className="text-xs text-muted" onClick={onClear}>{evidenceCopy.clear} · {evidenceCopy.active(active)}</button> : null}
    </div>
  );
}
