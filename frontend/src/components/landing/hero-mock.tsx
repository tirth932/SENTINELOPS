"use client";

import { motion, useReducedMotion } from "framer-motion";
import { useEffect, useState } from "react";

const beats = [
  { kind: "received", message: "Incident received · payment-service HTTP 500" },
  { kind: "tools", message: "Specialists query logs, metrics, traces, deploys" },
  { kind: "hypothesis", message: "Hypothesis ranked · bad deployment" },
  { kind: "verifier", message: "Verifier accepts · evidence cited" },
  { kind: "approval", message: "Approval card · rollback_demo_deployment" },
  { kind: "approved", message: "Human clicks Approve" },
  { kind: "recovery", message: "Recovery verified · healthy" },
];

export function HeroMock() {
  const reduced = useReducedMotion();
  const [step, setStep] = useState(reduced ? beats.length - 1 : 0);
  const [tilt, setTilt] = useState({ x: 0, y: 0 });
  const [spot, setSpot] = useState({ x: 50, y: 30 });

  useEffect(() => {
    if (reduced) return;
    const id = window.setInterval(() => setStep((value) => (value + 1) % beats.length), 1700);
    return () => window.clearInterval(id);
  }, [reduced]);

  const visible = beats.slice(0, step + 1);
  const showApproval = step >= 4;
  const recovered = step >= 6;
  const error = recovered ? 0.01 : 0.42;

  return (
    <div
      className="relative"
      onMouseMove={(event) => {
        if (reduced) return;
        const box = event.currentTarget.getBoundingClientRect();
        const px = (event.clientX - box.left) / box.width;
        const py = (event.clientY - box.top) / box.height;
        setTilt({ x: (py - 0.5) * -7, y: (px - 0.5) * 9 });
        setSpot({ x: px * 100, y: py * 100 });
      }}
      onMouseLeave={() => setTilt({ x: 0, y: 0 })}
      style={{ perspective: 1100 }}
    >
      <motion.div
        className="relative overflow-hidden rounded-3xl border border-border bg-card/85 p-4 shadow-[inset_0_1px_0_var(--highlight),0_30px_80px_rgba(0,0,0,0.28)] backdrop-blur-md sm:p-5"
        style={{ rotateX: tilt.x, rotateY: tilt.y, transformStyle: "preserve-3d" }}
        transition={{ type: "spring", stiffness: 180, damping: 22 }}
      >
        <div
          className="pointer-events-none absolute inset-0"
          style={{ background: `radial-gradient(420px circle at ${spot.x}% ${spot.y}%, color-mix(in srgb, var(--accent) 16%, transparent), transparent 55%)` }}
        />
        <div className="relative flex items-center justify-between gap-3 text-xs text-muted">
          <span className="font-mono text-text">INC-1042</span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-border px-2 py-0.5">
            <span className="live-dot h-1.5 w-1.5 rounded-full bg-accent" />
            Simulated telemetry
          </span>
        </div>
        <p className="relative mt-3 text-sm font-medium">Checkout 500s started after the last release</p>
        <Sparkline recovered={recovered} />
        <p className="relative mt-1 font-mono text-[11px] text-muted">error rate {error.toFixed(2)}</p>
        <ol className="relative mt-4 space-y-2" aria-live="polite">
          {visible.map((beat) => (
            <motion.li
              key={beat.kind}
              initial={reduced ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, ease: "easeOut" }}
              className="flex items-start gap-2 text-sm"
            >
              <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
              <span>
                {beat.message}
                {beat.kind === visible[visible.length - 1]?.kind && !recovered ? (
                  <span className="ml-0.5 inline-block h-4 w-px translate-y-0.5 bg-accent align-middle" aria-hidden />
                ) : null}
              </span>
            </motion.li>
          ))}
        </ol>
        {showApproval ? (
          <motion.div
            initial={reduced ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            className="relative mt-4 rounded-2xl border border-approval/40 bg-approval/10 p-3"
          >
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium uppercase tracking-[0.14em] text-approval">Approval gate</p>
              <span className="rounded-full border border-warning/40 px-2 py-0.5 text-[11px] text-warning">risk · medium</span>
            </div>
            <p className="mt-2 font-mono text-xs">rollback_demo_deployment</p>
            <pre className="mt-2 overflow-x-auto font-mono text-[11px] leading-5 text-muted">{`{ "service": "payment-service", "dry_run": true }`}</pre>
            <p className="mt-2 text-xs text-muted">Rollback returns the demo release. Dry-run only until a person approves.</p>
            <div className="mt-3 flex gap-2">
              <span className={`rounded-lg px-2 py-1 text-xs text-white ${step >= 5 ? "bg-[linear-gradient(135deg,var(--btn-from),var(--btn-to))]" : "border border-border"}`}>
                {step >= 5 ? "Approved" : "Approve"}
              </span>
              <span className="rounded-lg border border-border px-2 py-1 text-xs">Reject</span>
            </div>
          </motion.div>
        ) : null}
        {recovered ? (
          <p className="relative mt-3 text-sm text-success">Recovery verified · healthy. Health was read again.</p>
        ) : null}
      </motion.div>
    </div>
  );
}

function Sparkline({ recovered }: { recovered: boolean }) {
  const points = recovered ? "0,28 24,26 48,30 72,24 96,22 120,18 144,8 168,6" : "0,18 24,16 48,20 72,14 96,22 120,10 144,8 168,4";
  return (
    <svg viewBox="0 0 168 36" className="relative mt-3 h-9 w-full" aria-hidden>
      <polyline
        fill="none"
        stroke={recovered ? "var(--success)" : "var(--critical)"}
        strokeWidth="2"
        points={points}
      />
    </svg>
  );
}
