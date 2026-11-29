"use client";

import { motion } from "framer-motion";
import { CircleCheck, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { EVIDENCE_CARDS, EVIDENCE_NOTE } from "@/lib/copy/how-it-works";

export function EvidenceStep({ motionOn, showTechnical }: { motionOn: boolean; showTechnical: boolean }) {
  const [done, setDone] = useState<boolean[]>(() => EVIDENCE_CARDS.map(() => !motionOn));

  useEffect(() => {
    if (!motionOn) return;
    const timers = EVIDENCE_CARDS.map((_, index) =>
      window.setTimeout(() => {
        setDone((current) => current.map((item, itemIndex) => (itemIndex === index ? true : item)));
      }, 360 + index * 280),
    );
    return () => timers.forEach((timer) => window.clearTimeout(timer));
  }, [motionOn]);

  const settled = motionOn ? done : EVIDENCE_CARDS.map(() => true);

  return (
    <div>
      <ul className="grid gap-2 sm:grid-cols-2">
        {EVIDENCE_CARDS.map((card, index) => (
          <motion.li
            key={card.id}
            initial={motionOn ? { opacity: 0, y: 10 } : false}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, delay: index * 0.07, ease: "easeOut" }}
            className="rounded-2xl border border-[var(--hw-border)] bg-[var(--hw-card)] p-2.5 shadow-[inset_0_1px_0_var(--highlight)]"
          >
            <div className="flex items-center justify-between gap-2">
              <p className="text-sm font-semibold text-[var(--hw-ink)]">{card.title}</p>
              <span className="inline-flex items-center gap-1 text-[var(--accent)]">
                {settled[index] ? <CircleCheck size={15} /> : <LoaderCircle size={15} className="animate-spin" />}
              </span>
            </div>
            <p className="mt-1 text-sm leading-5 text-[var(--hw-ink)]">{card.finding}</p>
            <span className="mt-2 inline-flex rounded-full border border-[var(--hw-border)] px-2 py-0.5 font-mono text-[10px] text-[var(--hw-muted)]">
              {card.evidenceId}
            </span>
            {showTechnical ? <p className="mt-2 font-mono text-[10px] text-[var(--hw-muted)]">{card.tool}</p> : null}
          </motion.li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-[var(--hw-muted)]">{EVIDENCE_NOTE}</p>
    </div>
  );
}
