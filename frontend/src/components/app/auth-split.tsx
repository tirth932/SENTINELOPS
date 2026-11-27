"use client";

import { motion, useReducedMotion } from "framer-motion";
import Link from "next/link";
import { useEffect, useState } from "react";

const facts = [
  "Nothing is remediated until a person approves it.",
  "Recovery is checked by reading health again.",
  "Logs are untrusted data, not instructions.",
  "Twelve simulated scenarios. Real tool calls.",
];

export function AuthSplit({ children }: { children: React.ReactNode }) {
  const reduced = useReducedMotion();
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (reduced) return;
    const id = window.setInterval(() => setIndex((value) => (value + 1) % facts.length), 3200);
    return () => window.clearInterval(id);
  }, [reduced]);
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden overflow-hidden border-r border-border lg:block">
        <div className="absolute inset-0 bg-[radial-gradient(500px_circle_at_30%_20%,color-mix(in_srgb,var(--accent)_30%,transparent),transparent_60%)]" />
        <div className="relative flex h-full flex-col justify-between p-10">
          <Link href="/" className="flex items-center gap-2 font-semibold">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-[linear-gradient(135deg,var(--btn-from),var(--btn-to))] text-[10px] text-white">SO</span>
            SentinelOps
          </Link>
          <motion.p key={facts[index]} initial={reduced ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="max-w-md text-3xl font-semibold tracking-[-0.03em]">
            {facts[index]}
          </motion.p>
          <p className="text-sm text-muted">Sandbox telemetry is simulated. Approval stays in front of every write.</p>
        </div>
      </div>
      <div className="grid place-items-center px-4 py-10">
        <div className="w-full max-w-md">{children}</div>
      </div>
    </div>
  );
}
