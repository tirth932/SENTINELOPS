"use client";

import { Activity, FileText, GitBranch, ScrollText } from "lucide-react";
import { Hint } from "@/components/ui";
import type { EvidenceKind, EvidenceRef } from "@/lib/followup/parse-reply";

const icons: Record<EvidenceKind, typeof FileText> = {
  log: ScrollText,
  metric: Activity,
  trace: GitBranch,
  deploy: GitBranch,
  report: FileText,
  record: FileText,
};

export function EvidenceChips({ refs, onOpen }: { refs: EvidenceRef[]; onOpen: (ref: EvidenceRef) => void }) {
  if (!refs.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {refs.map((ref) => {
        const Icon = icons[ref.kind];
        const time = ref.time ? ref.time.slice(11, 19) : ref.kind;
        return (
          <Hint key={ref.id} label={`${ref.time ?? ref.kind} · ${ref.summary}`}>
            <button
              type="button"
              className="inline-flex items-center gap-1 rounded-full border border-border bg-elevated px-2 py-0.5 font-mono text-[11px] text-text transition-transform duration-150 hover:-translate-y-0.5 motion-reduce:transition-none motion-reduce:hover:translate-y-0"
              aria-label={`Evidence ${ref.n}, ${ref.kind}${ref.time ? `, ${time}` : ""}`}
              onClick={() => onOpen(ref)}
            >
              <Icon size={12} aria-hidden />[{ref.n}]
            </button>
          </Hint>
        );
      })}
    </div>
  );
}
