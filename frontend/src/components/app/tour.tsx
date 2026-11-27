"use client";

import { useSyncExternalStore, useState } from "react";
import { Button } from "@/components/ui";

const KEY = "sentinelops.tour";

const steps = [
  "This is the desk. Open incidents, approvals, and the report all start here.",
  "Open an investigation, such as INC-1042, from Investigations.",
  "Click Investigate. The run reads simulated telemetry. It does not change a real system.",
  "Watch the flow. Specialists read logs, metrics, traces, and deploys, then a verifier checks the cause.",
  "If a fix is proposed, you decide. Approve changes the simulator only.",
  "After a fix, health is read again. Recovered means that second check passed. Then read the report.",
];

const listeners = new Set<() => void>();
let override: boolean | null = null;

function emit() {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  queueMicrotask(() => {
    if (override !== null) return;
    try {
      if (window.localStorage.getItem(KEY) !== "done") {
        override = true;
        listener();
      }
    } catch {
      /* ignore */
    }
  });
  return () => listeners.delete(listener);
}

function tourOpen() {
  return override === true;
}

export function useTour() {
  const open = useSyncExternalStore(subscribe, tourOpen, () => false);
  const [step, setStep] = useState(0);

  function close() {
    override = false;
    try {
      window.localStorage.setItem(KEY, "done");
    } catch {
      /* ignore */
    }
    emit();
  }

  function replay() {
    override = true;
    setStep(0);
    emit();
  }

  return { open, step, setStep, close, replay, total: steps.length, text: steps[step] ?? steps[0] };
}

export function TourCard({
  open,
  step,
  total,
  text,
  onNext,
  onClose,
}: {
  open: boolean;
  step: number;
  total: number;
  text: string;
  onNext: () => void;
  onClose: () => void;
}) {
  if (!open) return null;
  const last = step >= total - 1;
  return (
    <aside className="fixed bottom-4 left-4 z-40 w-[min(100%-2rem,22rem)] rounded-2xl border border-border bg-card p-4 shadow-lg" role="dialog" aria-label="Guided tour">
      <p className="text-xs uppercase tracking-[0.14em] text-muted">
        Step {step + 1} of {total}
      </p>
      <p className="mt-2 text-sm leading-6">{text}</p>
      <div className="mt-3 flex gap-2">
        <Button size="sm" onClick={last ? onClose : onNext}>
          {last ? "Finish" : "Next"}
        </Button>
        <Button size="sm" variant="quiet" onClick={onClose}>
          Skip
        </Button>
      </div>
    </aside>
  );
}
