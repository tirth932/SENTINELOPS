"use client";

import type { RefObject } from "react";
import { FilterChips } from "@/components/app/evidence/filter-chips";
import { evidenceCopy } from "@/lib/copy/evidence";
import type { EvidenceKind } from "@/lib/evidence/normalize";

type Option = [string, string];

function Select({ label, value, onChange, options }: { label: string; value: string; onChange: (value: string) => void; options: Option[] }) {
  return (
    <label className="text-xs text-muted">
      {label}
      <select value={value} onChange={(event) => onChange(event.target.value)} className="ml-1 rounded-lg border border-border bg-card px-2 py-1 text-text">
        {options.map(([option, text]) => (
          <option key={`${label}-${option}`} value={option}>{text}</option>
        ))}
      </select>
    </label>
  );
}

export function EvidenceToolbar({
  searchRef,
  draft,
  onDraft,
  resultCount,
  type,
  incident,
  status,
  source,
  level,
  sort,
  from,
  to,
  grouped,
  kinds,
  levels,
  investigations,
  active,
  onChange,
  onExpand,
  onCollapse,
  onClear,
}: {
  searchRef: RefObject<HTMLInputElement | null>;
  draft: string;
  onDraft: (value: string) => void;
  resultCount: number;
  type: string;
  incident: string;
  status: string;
  source: string;
  level: string;
  sort: string;
  from: string;
  to: string;
  grouped: boolean;
  kinds: EvidenceKind[];
  levels: string[];
  investigations: Option[];
  active: number;
  onChange: (patch: Record<string, string>) => void;
  onExpand: () => void;
  onCollapse: () => void;
  onClear: () => void;
}) {
  return (
    <div className="sticky top-0 z-20 space-y-3 rounded-2xl border border-border bg-bg/90 p-3 backdrop-blur">
      <div className="flex flex-wrap items-center gap-2">
        <label className="min-w-[min(100%,220px)] flex-1 text-sm">
          <span className="sr-only">{evidenceCopy.search}</span>
          <input ref={searchRef} value={draft} onChange={(event) => onDraft(event.target.value)} placeholder={evidenceCopy.searchPlaceholder} className="h-10 w-full rounded-xl border border-border bg-card px-3" />
        </label>
        {draft ? <button type="button" className="text-xs text-muted" onClick={() => { onDraft(""); onChange({ q: "" }); }}>{evidenceCopy.clearSearch}</button> : null}
        <p className="text-xs text-muted" aria-live="polite">{evidenceCopy.results(resultCount)}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Select label={evidenceCopy.type} value={type} onChange={(value) => onChange({ type: value, bucket: "" })} options={[["", evidenceCopy.allTypes], ...kinds.map((kind) => [kind, evidenceCopy.kinds[kind]] as Option)]} />
        <Select label={evidenceCopy.investigation} value={incident} onChange={(value) => onChange({ incident: value })} options={[["", evidenceCopy.allInvestigations], ...investigations]} />
        <Select label={evidenceCopy.status} value={status} onChange={(value) => onChange({ status: value })} options={[["", evidenceCopy.allStatuses], ["verified", evidenceCopy.verified], ["unverified", evidenceCopy.unverified]]} />
        <Select label={evidenceCopy.source} value={source} onChange={(value) => onChange({ source: value })} options={[["", evidenceCopy.allSources], ["simulated", evidenceCopy.simulated], ["uploaded", evidenceCopy.uploaded], ["agent", evidenceCopy.agent]]} />
        <Select label={evidenceCopy.level} value={level} onChange={(value) => onChange({ level: value })} options={[["", evidenceCopy.allLevels], ...levels.map((item) => [item, item === "WARNING" ? "Warn" : item.charAt(0) + item.slice(1).toLowerCase()] as Option)]} />
        <Select label={evidenceCopy.sort} value={sort} onChange={(value) => onChange({ sort: value })} options={[["newest", evidenceCopy.newest], ["oldest", evidenceCopy.oldest], ["severity", evidenceCopy.severity]]} />
        <label className="text-xs text-muted">{evidenceCopy.from}<input type="date" value={from} onChange={(event) => onChange({ from: event.target.value })} className="ml-1 rounded-lg border border-border bg-card px-2 py-1" /></label>
        <label className="text-xs text-muted">{evidenceCopy.to}<input type="date" value={to} onChange={(event) => onChange({ to: event.target.value })} className="ml-1 rounded-lg border border-border bg-card px-2 py-1" /></label>
      </div>
      <FilterChips grouped={grouped} onGrouped={() => onChange({ view: "grouped" })} onFlat={() => onChange({ view: "flat" })} onExpand={onExpand} onCollapse={onCollapse} active={active} onClear={onClear} />
    </div>
  );
}
