"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { GLOSSARY, type TermId } from "@/lib/copy/how-it-works";
import { Hint } from "@/components/ui";

const TERMS: Record<string, TermId> = {
  evidence: "evidence",
  hypothesis: "hypothesis",
  verifier: "verifier",
  dryRun: "dryRun",
  blastRadius: "blastRadius",
};

const LABELS: Record<TermId, string> = {
  evidence: "evidence",
  hypothesis: "hypothesis",
  verifier: "verifier",
  dryRun: "dry run",
  blastRadius: "blast radius",
};

export function RichText({ text }: { text: string }) {
  const parts = text.split(/(\{\{[a-zA-Z]+\}\})/g);
  return (
    <>
      {parts.map((part, index) => {
        const token = part.match(/^\{\{([a-zA-Z]+)\}\}$/)?.[1];
        const id = token ? TERMS[token] : undefined;
        if (!id) return <span key={index}>{part}</span>;
        return (
          <Hint key={index} label={GLOSSARY[id]}>
            <button
              type="button"
              className="rounded-sm underline decoration-dotted decoration-[var(--hw-muted)] underline-offset-[3px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
            >
              {LABELS[id]}
            </button>
          </Hint>
        );
      })}
    </>
  );
}

export function TechnicalDetail({
  open,
  onToggle,
  code,
}: {
  open: boolean;
  onToggle: () => void;
  code: string;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="mt-4">
      <button
        type="button"
        aria-expanded={open}
        onClick={onToggle}
        className="text-xs font-semibold text-[var(--accent)] underline-offset-2 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
      >
        {open ? "Hide technical detail" : "Show technical detail"}
      </button>
      {open ? (
        <div className="relative mt-2">
          <pre className="overflow-x-auto rounded-xl border border-[var(--hw-border)] bg-[var(--hw-canvas)] p-3 pr-16 font-mono text-[11px] leading-5 text-[var(--hw-ink)]">
            {code}
          </pre>
          <button
            type="button"
            className="absolute top-2 right-2 inline-flex items-center gap-1 rounded-md border border-[var(--hw-border)] bg-[var(--hw-card)] px-2 py-1 text-[10px] font-semibold text-[var(--hw-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]"
            onClick={() => {
              void navigator.clipboard?.writeText(code).then(() => {
                setCopied(true);
                window.setTimeout(() => setCopied(false), 1200);
              });
            }}
          >
            {copied ? <Check size={12} /> : <Copy size={12} />}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      ) : null}
    </div>
  );
}
