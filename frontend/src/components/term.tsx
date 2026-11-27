"use client";

import { Hint } from "@/components/ui";
import { glossary } from "@/lib/copy";

export function Term({ id, children }: { id: keyof typeof glossary; children?: React.ReactNode }) {
  const entry = glossary[id];
  return (
    <Hint label={entry.definition}>
      <button type="button" className="cursor-help border-b border-dotted border-muted text-inherit">
        {children ?? entry.term}
      </button>
    </Hint>
  );
}
