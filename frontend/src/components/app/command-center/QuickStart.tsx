"use client";

import { Check } from "lucide-react";
import { useSyncExternalStore } from "react";
import { quickStartSteps } from "@/lib/command-center";
import { commandCopy } from "@/lib/copy/command-center";
import type { IncidentBrief } from "@/lib/types";
import { Button } from "@/components/ui";

const KEY = "sentinelops.quickstart-dismissed";
const listeners = new Set<() => void>();
let dismissed = false;

function subscribe(listener: () => void) {
  listeners.add(listener);
  queueMicrotask(() => {
    try {
      if (!dismissed && window.localStorage.getItem(KEY) === "1") {
        dismissed = true;
        listener();
      }
    } catch {
      /* ignore */
    }
  });
  return () => listeners.delete(listener);
}

function hideQuickStart() {
  dismissed = true;
  try {
    window.localStorage.setItem(KEY, "1");
  } catch {
    /* ignore */
  }
  listeners.forEach((listener) => listener());
}

export function QuickStart({
  incidents,
  resolved,
  onStart,
}: {
  incidents: IncidentBrief[];
  resolved: number;
  onStart: () => void;
}) {
  const steps = quickStartSteps(incidents);
  const finished = steps.finished || resolved > 0;
  const flags = [steps.opened || finished, steps.investigated || finished, finished];
  const done = flags.filter(Boolean).length;
  const hidden = useSyncExternalStore(subscribe, () => dismissed, () => false);
  if (hidden || done === flags.length) return null;
  return (
    <section className="rounded-3xl border border-border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold">{commandCopy.quickTitle}</h2>
          <p className="mt-1 text-xs leading-5 text-muted">{commandCopy.quickBody}</p>
        </div>
        <span className="grid h-10 w-10 place-items-center rounded-full border border-accent text-xs font-semibold text-accent" aria-label={`${done} of ${flags.length}`}>
          {done}/{flags.length}
        </span>
      </div>
      <ul className="mt-3 space-y-2 text-sm">
        {commandCopy.quickItems.map((label, index) => (
          <li key={label} className="flex items-start gap-2">
            <span className={`mt-0.5 grid h-4 w-4 place-items-center rounded-full border ${flags[index] ? "border-success bg-success text-white" : "border-border"}`}>
              {flags[index] ? <Check size={10} /> : null}
            </span>
            <span className={flags[index] ? "text-muted" : ""}>{label}</span>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button type="button" size="sm" onClick={onStart}>
          {commandCopy.quickStart}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="quiet"
          onClick={hideQuickStart}
        >
          {commandCopy.quickHide}
        </Button>
      </div>
    </section>
  );
}
