"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import type { NodeDef } from "@/components/landing/agent-graph/config";
import { KIND_COLOR } from "@/components/landing/agent-graph/config";

const accessCopy = {
  read: { label: "Read only", className: "border-accent/40 bg-accent/10 text-accent" },
  write: { label: "Writes to simulator", className: "border-warning/50 bg-warning/15 text-warning" },
  gate: { label: "Human gate", className: "border-approval/50 bg-approval/15 text-approval" },
  memory: { label: "Memory policy", className: "border-info/50 bg-info/15 text-info" },
  none: { label: "No system write", className: "border-[var(--ag-node-border)] text-[var(--ag-muted)]" },
} as const;

export function NodeDetailsPanel({ node }: { node: NodeDef }) {
  const reduced = useReducedMotion();
  const access = accessCopy[node.details.access];
  return (
    <div className="max-h-[42vh] overflow-y-auto rounded-3xl border border-[var(--ag-node-border)] bg-[var(--ag-node)] p-4 shadow-[0_18px_50px_rgba(11,18,32,0.1)] lg:max-h-[calc(100vh-7rem)]">
      <AnimatePresence mode="wait">
        <motion.div
          key={node.id}
          initial={reduced ? false : { opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduced ? undefined : { opacity: 0, y: -4 }}
          transition={{ duration: 0.22, ease: "easeOut" }}
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em]" style={{ color: KIND_COLOR[node.kind] }}>
                Node details
              </p>
              <h3 className="mt-1 text-lg font-semibold tracking-tight text-[var(--ag-ink)]">{node.title}</h3>
            </div>
            <span className={`shrink-0 rounded-full border px-2 py-1 text-[11px] font-semibold ${access.className}`}>{access.label}</span>
          </div>
          <p className="mt-3 text-sm leading-6 text-[var(--ag-ink)]">{node.details.role}</p>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
            <List title="Can do" items={node.details.can} mark="can" />
            <List title="Cannot do" items={node.details.cannot} mark="cannot" />
          </div>
          <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--ag-muted)]">Tools</p>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {node.details.tools.map((tool) => (
              <li key={tool} className="rounded-full border border-[var(--ag-node-border)] bg-[var(--ag-canvas)] px-2 py-1 font-mono text-[11px] text-[var(--ag-ink)]">
                {tool}
              </li>
            ))}
          </ul>
          <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--ag-muted)]">Outputs</p>
          <p className="mt-1 text-sm leading-6 text-[var(--ag-ink)]">{node.details.outputs}</p>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

function List({ title, items, mark }: { title: string; items: string[]; mark: "can" | "cannot" }) {
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--ag-muted)]">{title}</p>
      <ul className="mt-2 space-y-1.5">
        {items.map((item) => (
          <li key={item} className="flex gap-2 text-sm leading-5 text-[var(--ag-ink)]">
            <span className={mark === "can" ? "text-success" : "text-critical"} aria-hidden>
              {mark === "can" ? "✓" : "✕"}
            </span>
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
