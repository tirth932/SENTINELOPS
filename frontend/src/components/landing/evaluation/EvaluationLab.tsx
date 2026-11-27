"use client";

import { Check, CircleHelp, Layers, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { evaluationSection, outcomeCopy, scenarioCopy, type OutcomeId } from "@/lib/copy/landing";
import { Reveal } from "@/components/landing/shared";
import { outcomeTone, scenarios } from "./scenarios";

const filters: { id: "all" | OutcomeId; label: string }[] = [
  { id: "all", label: "All" },
  { id: "supported", label: outcomeCopy.supported.filter },
  { id: "rejected", label: outcomeCopy.rejected.filter },
  { id: "multiple", label: outcomeCopy.multiple.filter },
  { id: "insufficient", label: outcomeCopy.insufficient.filter },
];

const outcomeIcon: Record<OutcomeId, LucideIcon> = {
  supported: Check,
  multiple: Layers,
  rejected: X,
  insufficient: CircleHelp,
};

export function EvaluationLab() {
  const [filter, setFilter] = useState<(typeof filters)[number]["id"]>("all");
  const [open, setOpen] = useState<string | null>(null);
  const visible = scenarios.filter((item) => filter === "all" || item.outcome === filter);
  return (
    <section id={evaluationSection.id} className="lower-landing px-5 py-24 sm:px-8 lg:py-32">
      <div className="mx-auto max-w-[1200px]">
        <div className="flex flex-col items-center gap-8 lg:flex-row lg:items-center lg:justify-between">
          <ScoreRing />
          <header className="max-w-3xl text-center lg:text-left">
            <p className="text-xs font-medium uppercase tracking-[0.18em] text-accent">{evaluationSection.eyebrow}</p>
            <h2 className="mt-3 text-3xl font-semibold tracking-[-0.03em] sm:text-4xl">{evaluationSection.heading}</h2>
            <p className="mt-3 text-base leading-7 text-[var(--ll-muted)]">{evaluationSection.subcopy}</p>
          </header>
        </div>
        <div className="mt-8 flex flex-wrap justify-center gap-2 lg:justify-start" role="group" aria-label="Filter by outcome">
          {filters.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={filter === item.id}
              onClick={() => setFilter(item.id)}
              className={`rounded-full border px-3 py-1.5 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)] ${
                filter === item.id ? "border-accent bg-accent/10 text-[var(--ll-ink)]" : "border-[var(--ll-border)] text-[var(--ll-muted)]"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <ul className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {visible.map((item, index) => {
            const copy = scenarioCopy[item.id];
            const Icon = item.icon;
            const Outcome = outcomeIcon[item.outcome];
            const expanded = open === item.id;
            return (
              <li key={item.id} className="h-full">
                <Reveal index={index} className="h-full">
                  <button
                    type="button"
                    aria-expanded={expanded}
                    onMouseEnter={() => setOpen(item.id)}
                    onFocus={() => setOpen(item.id)}
                    onClick={() => setOpen(expanded ? null : item.id)}
                    className="flex h-full w-full flex-col rounded-2xl border border-[var(--ll-border)] bg-[var(--ll-card)] p-4 text-left shadow-[inset_0_1px_0_var(--ll-highlight)] transition-transform hover:-translate-y-0.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
                  >
                    <span className="grid h-9 w-9 place-items-center rounded-xl bg-[var(--ll-tint)]">
                      <Icon size={16} />
                    </span>
                    <span className="mt-3 font-medium">{copy.title}</span>
                    <span className="mt-1 text-sm leading-6 text-[var(--ll-muted)]">{copy.problem}</span>
                    <span className={`mt-3 inline-flex w-fit items-center gap-1 rounded-full border px-2 py-1 text-[11px] font-medium ${outcomeTone[item.outcome]}`}>
                      <Outcome size={12} />
                      {outcomeCopy[item.outcome].label}
                    </span>
                    <span className="mt-2 font-mono text-[10px] text-[var(--ll-muted)]">{item.id}</span>
                    {expanded ? (
                      <span className="mt-3 block text-sm leading-6">
                        {copy.should} Specialists: {item.agents.join(", ")}.
                      </span>
                    ) : null}
                  </button>
                </Reveal>
              </li>
            );
          })}
        </ul>
        {visible.length === 0 ? <p className="mt-4 text-sm text-[var(--ll-muted)]">No scenarios in this group.</p> : null}
        <Link
          href="/evaluations"
          className="mt-8 flex items-center justify-between gap-4 rounded-2xl border border-[var(--ll-border)] bg-[var(--ll-tint)] px-5 py-4 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
        >
          <span>
            {evaluationSection.cta} <span aria-hidden>→</span> {evaluationSection.ctaTarget}
          </span>
        </Link>
      </div>
    </section>
  );
}

function ScoreRing() {
  return (
    <div className="shrink-0 text-center">
      <div className="grid h-28 w-28 place-items-center rounded-full border-4 border-accent/70 bg-[var(--ll-card)]">
        <span>
          <span className="block font-mono text-3xl">{evaluationSection.ringValue}</span>
          <span className="text-xs text-[var(--ll-muted)]">{evaluationSection.ringUnit}</span>
        </span>
      </div>
      <p className="mt-3 max-w-[16rem] text-xs leading-5 text-[var(--ll-muted)]">{evaluationSection.ringNote}</p>
      <p className="mt-1 max-w-[16rem] text-xs leading-5 text-[var(--ll-muted)]">{evaluationSection.ringEmpty}</p>
    </div>
  );
}
