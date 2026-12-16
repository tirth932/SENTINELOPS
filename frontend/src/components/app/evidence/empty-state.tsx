"use client";

import Link from "next/link";
import { evidenceCopy } from "@/lib/copy/evidence";

export function EmptyState({ onClear }: { onClear?: () => void }) {
  if (onClear) {
    return (
      <div className="rounded-3xl border border-border p-6">
        <h2 className="text-lg font-medium">{evidenceCopy.noMatchTitle}</h2>
        <p className="mt-1 text-sm text-muted">{evidenceCopy.noMatchBody}</p>
        <button type="button" className="mt-3 text-sm text-accent" onClick={onClear}>{evidenceCopy.clear}</button>
      </div>
    );
  }
  return (
    <div className="rounded-3xl border border-border p-6">
      <h2 className="text-lg font-medium">{evidenceCopy.emptyTitle}</h2>
      <p className="mt-1 text-sm text-muted">{evidenceCopy.emptyBody}</p>
      <div className="mt-3 flex flex-wrap gap-3">
        <Link href="/investigations/new" className="text-sm text-accent">{evidenceCopy.start}</Link>
        <Link href="/incidents" className="text-sm text-accent">{evidenceCopy.demo}</Link>
      </div>
    </div>
  );
}
