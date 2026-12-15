"use client";

import { useState } from "react";
import { toast } from "sonner";
import { followUpCopy } from "@/lib/copy/follow-up";
import { tokenizeSql } from "@/lib/followup/sql";
import { cn } from "@/lib/utils";

const tokenClass = {
  keyword: "text-accent-2",
  string: "text-success",
  number: "text-info",
  ident: "text-text",
  plain: "text-text",
} as const;

export function CodeBlock({ text, sql = false }: { text: string; sql?: boolean }) {
  const [open, setOpen] = useState(false);
  const lines = text.split("\n");
  const hidden = lines.length > 6 && !open;
  const visible = hidden ? lines.slice(0, 6).join("\n") : text;
  const tokens = sql ? tokenizeSql(visible) : null;

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      toast.success(followUpCopy.copied);
    } catch {
      toast.error(followUpCopy.copyFailed);
    }
  }

  return (
    <div className="overflow-hidden rounded-xl border border-border bg-bg/70">
      <div className="flex justify-end border-b border-border px-2 py-1">
        <button type="button" className="text-[11px] text-muted hover:text-text" onClick={() => void copy()}>
          {followUpCopy.copyAnswer}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 font-mono text-xs leading-5">
        <code>
          {tokens
            ? tokens.map((token, index) => (
                <span key={index} className={tokenClass[token.type]}>
                  {token.text}
                </span>
              ))
            : visible}
        </code>
      </pre>
      {lines.length > 6 ? (
        <button type="button" className={cn("px-3 pb-2 text-xs text-accent")} onClick={() => setOpen((value) => !value)}>
          {open ? followUpCopy.showLess : followUpCopy.showMore}
        </button>
      ) : null}
    </div>
  );
}
