"use client";

import { Hint } from "@/components/ui";
import { pageHelp } from "@/lib/copy";

export function PageIntro({ id }: { id: keyof typeof pageHelp }) {
  const page = pageHelp[id];
  return (
    <div className="mt-1 flex items-start gap-2">
      <p className="max-w-3xl text-sm text-muted">{page.subtitle}</p>
      <Hint label={page.help}>
        <button type="button" className="rounded-full border border-border px-2 py-0.5 text-xs" aria-label="Page help">
          ?
        </button>
      </Hint>
    </div>
  );
}
