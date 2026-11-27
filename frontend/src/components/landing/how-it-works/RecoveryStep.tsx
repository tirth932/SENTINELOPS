"use client";

import { useState } from "react";
import { RECOVERY_COPY } from "@/lib/copy/how-it-works";

const healthy = "M 4 28 C 28 28, 36 26, 52 24 S 84 18, 110 16 S 150 8, 176 6";
const stuck = "M 4 10 C 30 12, 48 8, 70 14 S 120 11, 150 16 S 168 12, 176 13";

export function RecoveryStep({ motionOn }: { motionOn: boolean; showTechnical: boolean }) {
  const [wrong, setWrong] = useState(false);
  const path = wrong ? stuck : healthy;
  return (
    <div>
      <div className="mb-3 flex justify-end">
        <button
          type="button"
          aria-pressed={wrong}
          onClick={() => setWrong((value) => !value)}
          className="rounded-full border border-[var(--hw-border)] bg-[var(--hw-card)] px-3 py-1 text-xs font-semibold text-[var(--hw-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]"
        >
          Show a wrong fix
        </button>
      </div>
      <article className="rounded-2xl border border-[var(--hw-border)] bg-[var(--hw-card)] p-4">
        <div className="flex items-end justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--hw-muted)]">Error rate</p>
            <p className="mt-1 font-mono text-2xl font-semibold text-[var(--hw-ink)]">
              {RECOVERY_COPY.before}
              <span className="px-2 text-base text-[var(--hw-muted)]">→</span>
              <span className={wrong ? "text-critical" : "text-success"}>{wrong ? RECOVERY_COPY.wrong : RECOVERY_COPY.after}</span>
            </p>
          </div>
          <p className={`rounded-full px-2 py-1 text-xs font-semibold ${wrong ? "bg-critical/15 text-critical" : "bg-success/15 text-success"}`}>
            {wrong ? "Not recovered" : "Recovered"}
          </p>
        </div>
        <svg viewBox="0 0 180 36" className="mt-3 h-16 w-full" aria-hidden>
          <path
            key={path}
            d={path}
            fill="none"
            stroke={wrong ? "var(--critical)" : "var(--success)"}
            strokeWidth="2.4"
            strokeLinecap="round"
            pathLength={1}
            className={motionOn ? "how-draw" : undefined}
          />
        </svg>
        <div className="mt-3 flex flex-wrap gap-2">
          {RECOVERY_COPY.services.map((service) => (
            <span key={service} className={`rounded-full border px-2 py-1 text-xs font-medium ${wrong ? "border-critical/40 text-critical" : "border-success/40 text-success"}`}>
              {service}
            </span>
          ))}
          <span className="rounded-full border border-[var(--hw-border)] px-2 py-1 text-xs font-semibold text-[var(--hw-ink)]">Checked independently</span>
        </div>
        <p className="mt-3 text-sm leading-6 text-[var(--hw-ink)]">{wrong ? RECOVERY_COPY.bad : RECOVERY_COPY.ok}</p>
      </article>
    </div>
  );
}
