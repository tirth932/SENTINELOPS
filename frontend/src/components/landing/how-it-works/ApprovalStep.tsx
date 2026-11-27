"use client";

import { motion } from "framer-motion";
import { MousePointer2 } from "lucide-react";
import { useState } from "react";
import { APPROVAL_CARD, GLOSSARY } from "@/lib/copy/how-it-works";
import { Hint } from "@/components/ui";

type Choice = "approve" | "changes" | "reject" | null;

export function ApprovalStep({ motionOn }: { motionOn: boolean; showTechnical: boolean }) {
  const [choice, setChoice] = useState<Choice>(null);
  return (
    <div className="relative">
      {motionOn ? (
        <motion.span
          aria-hidden
          className="pointer-events-none absolute -inset-3 rounded-[28px] border-2 border-[var(--approval)]"
          initial={{ opacity: 0.85, scale: 0.96 }}
          animate={{ opacity: 0, scale: 1.04 }}
          transition={{ duration: 0.7, ease: "easeOut" }}
        />
      ) : null}
      <article className="relative overflow-hidden rounded-2xl border-2 border-[var(--approval)] bg-[var(--hw-card)] p-4 shadow-[0_16px_40px_color-mix(in_srgb,var(--approval)_18%,transparent)]">
        <span className="pointer-events-none absolute inset-0 rounded-2xl border border-[var(--approval)] opacity-70 [animation:how-ring_1.8s_ease-in-out_infinite]" aria-hidden />
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--approval)]">Waiting for a human…</p>
        <h4 className="mt-1 text-lg font-semibold text-[var(--hw-ink)]">{APPROVAL_CARD.action}</h4>
        <p className="mt-2 text-sm leading-6 text-[var(--hw-ink)]">{APPROVAL_CARD.why}</p>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-full border border-warning/50 bg-warning/15 px-2 py-1 font-semibold text-warning">Risk · {APPROVAL_CARD.risk}</span>
          <Hint label={GLOSSARY.blastRadius}>
            <button type="button" className="rounded-sm text-[var(--hw-muted)] underline decoration-dotted underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]">
              What could be affected
            </button>
          </Hint>
          {APPROVAL_CARD.affected.map((service) => (
            <span key={service} className="rounded-full border border-[var(--hw-border)] px-2 py-1 text-[var(--hw-ink)]">
              {service}
            </span>
          ))}
        </div>
        <p className="mt-3 text-sm text-[var(--hw-ink)]">
          <span className="font-semibold">How to undo. </span>
          {APPROVAL_CARD.undo}
        </p>
        <p className="mt-2 rounded-xl border border-success/40 bg-success/10 px-3 py-2 text-sm text-success">{APPROVAL_CARD.dryRun}</p>
        <div className="relative mt-4 flex flex-wrap gap-2">
          <button type="button" onClick={() => setChoice("approve")} className="rounded-xl bg-[var(--approval)] px-3 py-2 text-sm font-semibold text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]">
            Approve
          </button>
          <button type="button" onClick={() => setChoice("changes")} className="rounded-xl border border-[var(--hw-border)] px-3 py-2 text-sm font-semibold text-[var(--hw-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]">
            Request changes
          </button>
          <button type="button" onClick={() => setChoice("reject")} className="rounded-xl border border-[var(--hw-border)] px-3 py-2 text-sm font-semibold text-[var(--hw-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]">
            Reject
          </button>
          {motionOn && choice == null ? (
            <span className="how-cursor pointer-events-none absolute top-2 left-8 text-[var(--hw-ink)]" aria-hidden>
              <MousePointer2 size={16} fill="currentColor" />
            </span>
          ) : null}
        </div>
        <ul className="mt-3 space-y-1 text-xs leading-5 text-[var(--hw-muted)]">
          <li className={choice === "approve" ? "font-semibold text-[var(--approval)]" : undefined}>Approve — {APPROVAL_CARD.consequences.approve}</li>
          <li className={choice === "changes" ? "font-semibold text-[var(--hw-ink)]" : undefined}>Request changes — {APPROVAL_CARD.consequences.changes}</li>
          <li className={choice === "reject" ? "font-semibold text-critical" : undefined}>Reject — {APPROVAL_CARD.consequences.reject}</li>
        </ul>
      </article>
    </div>
  );
}
