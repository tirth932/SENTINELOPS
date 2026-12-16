"use client";

import { Hint } from "@/components/ui";
import { pageHelp } from "@/lib/copy";

export function PageIntro({ id, helpLabel = "Page help" }: { id: keyof typeof pageHelp; helpLabel?: string }) {
  const page = pageHelp[id];
  const named = helpLabel !== "Page help";
  return (
    <div className="mt-1 flex items-start gap-2">
      <p className="max-w-3xl text-sm text-muted">{page.subtitle}</p>
      <Hint label={page.help}>
        <button type="button" className={named ? "shrink-0 rounded-full border border-border px-2 py-0.5 text-xs" : "rounded-full border border-border px-2 py-0.5 text-xs"} aria-label={helpLabel}>
          {named ? helpLabel : "?"}
        </button>
      </Hint>
    </div>
  );
}
