"use client";

import { motion } from "framer-motion";
import { CircleCheck, CircleX } from "lucide-react";
import { useState } from "react";
import { CAUSE_ACCEPTED, CAUSE_UNCLEAR } from "@/lib/copy/how-it-works";

export function HypothesisStep({ motionOn }: { motionOn: boolean; showTechnical: boolean }) {
  const [unclear, setUnclear] = useState(false);
  const story = unclear ? CAUSE_UNCLEAR : CAUSE_ACCEPTED;
  return (
    <div>
      <div className="mb-3 flex justify-end">
        <button
          type="button"
          aria-pressed={unclear}
          onClick={() => setUnclear((value) => !value)}
          className="rounded-full border border-[var(--hw-border)] bg-[var(--hw-card)] px-3 py-1 text-xs font-semibold text-[var(--hw-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]"
        >
          See an unclear case
        </button>
      </div>
      <motion.article
        key={story.verdict}
        initial={motionOn ? { opacity: 0, y: 10 } : false}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        className="rounded-2xl border border-[var(--hw-border)] bg-[var(--hw-card)] p-4"
      >
        <h4 className="text-base font-semibold text-[var(--hw-ink)]">{story.title}</h4>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <Column title="Supports" tone="text-success" items={story.supports.map((item) => `${item.text}`)} chips={story.supports.map((item) => item.id)} empty="None" />
          <Column title="Contradicts" tone="text-critical" items={story.contradicts.map((item) => item.text)} chips={story.contradicts.map((item) => item.id)} empty="0 items" />
          <Column title="Missing" tone="text-warning" items={story.missing} chips={[]} empty="None" />
        </div>
        <p className={`mt-4 flex items-center gap-2 rounded-xl border px-3 py-2 text-sm font-medium ${story.accepted ? "border-success/40 bg-success/10 text-success" : "border-critical/40 bg-critical/10 text-critical"}`}>
          {story.accepted ? <CircleCheck size={16} /> : <CircleX size={16} />}
          {story.verdict}
        </p>
      </motion.article>
    </div>
  );
}

function Column({ title, tone, items, chips, empty }: { title: string; tone: string; items: string[]; chips: string[]; empty: string }) {
  return (
    <div className="rounded-xl border border-[var(--hw-border)] bg-[var(--hw-canvas)] p-3">
      <p className={`text-[11px] font-semibold uppercase tracking-[0.12em] ${tone}`}>{title}</p>
      {items.length === 0 ? <p className="mt-2 text-sm text-[var(--hw-muted)]">{empty}</p> : null}
      <ul className="mt-2 space-y-2">
        {items.map((item, index) => (
          <li key={item} className="text-sm leading-5 text-[var(--hw-ink)]">
            {item}
            {chips[index] ? (
              <span className="mt-1 block w-fit rounded-full border border-[var(--hw-border)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--hw-muted)]">{chips[index]}</span>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
