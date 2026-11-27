"use client";

import Link from "next/link";
import { useState } from "react";
import { HOW_CTA, REPORT_DOC } from "@/lib/copy/how-it-works";
import { Button } from "@/components/ui";

export function ReportStep({ motionOn }: { motionOn: boolean; showTechnical: boolean }) {
  const [hover, setHover] = useState<string | null>(null);
  return (
    <div className={motionOn ? "animate-none" : undefined}>
      <article className="rounded-2xl border border-[var(--hw-border)] bg-[var(--hw-card)] p-4">
        <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--hw-muted)]">INC-1042 · report</p>
        <h4 className="mt-1 text-base font-semibold text-[var(--hw-ink)]">Executive summary</h4>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-sm leading-6 text-[var(--hw-ink)]">
          {REPORT_DOC.summary.map((line, index) => (
            <li key={line}>
              {line}{" "}
              <Cite id={REPORT_DOC.cites[Math.min(index, REPORT_DOC.cites.length - 1)].id} active={hover} onHover={setHover} />
            </li>
          ))}
        </ul>
        <p className="mt-3 text-sm text-[var(--hw-ink)]">
          <span className="font-semibold">Root cause. </span>
          {REPORT_DOC.cause} <Cite id="EV-104" active={hover} onHover={setHover} />
        </p>
        <ol className="mt-3 flex flex-wrap gap-2 text-[11px] text-[var(--hw-muted)]">
          {REPORT_DOC.timeline.map((item, index) => (
            <li key={item} className="rounded-full border border-[var(--hw-border)] px-2 py-1">
              {index + 1}. {item}
            </li>
          ))}
        </ol>
        <p className="mt-3 text-sm text-[var(--hw-ink)]">
          <span className="font-semibold">Fix and result. </span>
          {REPORT_DOC.result}
        </p>
        <ul className="mt-3 space-y-1">
          {REPORT_DOC.cites.map((cite) => (
            <li
              key={cite.id}
              onMouseEnter={() => setHover(cite.id)}
              onMouseLeave={() => setHover(null)}
              className={`rounded-lg px-2 py-1 text-xs ${hover === cite.id ? "bg-accent/15 text-[var(--hw-ink)]" : "text-[var(--hw-muted)]"}`}
            >
              <span className="mr-2 font-mono">{cite.id}</span>
              {cite.label}
            </li>
          ))}
        </ul>
        <div className="mt-4 flex flex-wrap gap-2">
          {REPORT_DOC.memory.map((item) => (
            <span
              key={item.label}
              className={`rounded-full border px-2 py-1 text-[11px] font-semibold ${
                item.tone === "good"
                  ? "border-success/40 text-success"
                  : item.tone === "info"
                    ? "border-info/40 text-info"
                    : "border-[var(--hw-border)] text-[var(--hw-muted)]"
              }`}
            >
              {item.label}: {item.note}
            </span>
          ))}
        </div>
      </article>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <p className="text-sm text-[var(--hw-ink)]">{HOW_CTA.line}</p>
        <Button asChild size="sm">
          <Link href="/register">{HOW_CTA.console}</Link>
        </Button>
        <Button asChild size="sm" variant="quiet">
          <Link href="/login?demo=1">{HOW_CTA.demo}</Link>
        </Button>
      </div>
    </div>
  );
}

function Cite({ id, active, onHover }: { id: string; active: string | null; onHover: (id: string | null) => void }) {
  return (
    <button
      type="button"
      onMouseEnter={() => onHover(id)}
      onMouseLeave={() => onHover(null)}
      onFocus={() => onHover(id)}
      onBlur={() => onHover(null)}
      className={`rounded-full border px-1.5 py-0.5 font-mono text-[10px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)] ${active === id ? "border-accent bg-accent/15 text-[var(--hw-ink)]" : "border-[var(--hw-border)] text-[var(--hw-muted)]"}`}
    >
      {id}
    </button>
  );
}
