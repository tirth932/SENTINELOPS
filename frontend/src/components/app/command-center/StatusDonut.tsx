"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { getStatusBreakdown } from "@/lib/command-center";
import { commandCopy } from "@/lib/copy/command-center";
import type { IncidentBrief } from "@/lib/types";

const fills = ["var(--info)", "var(--accent)", "var(--approval)", "var(--success)", "var(--critical)"];

export function StatusDonut({ incidents }: { incidents: IncidentBrief[] }) {
  const slices = getStatusBreakdown(incidents).map((slice, index) => ({ ...slice, fill: fills[index % fills.length] }));
  const total = slices.reduce((sum, slice) => sum + slice.value, 0);
  return (
    <section className="rounded-3xl border border-border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight)]">
      <h2 className="text-sm font-semibold">{commandCopy.statusTitle}</h2>
      <p className="mt-1 text-xs leading-5 text-muted">{commandCopy.statusNote}</p>
      {total === 0 ? (
        <div className="mt-4 grid h-40 place-items-center rounded-full border border-dashed border-border text-sm text-muted">{commandCopy.noStatus}</div>
      ) : (
        <div className="relative mt-2 h-44">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={slices} dataKey="value" nameKey="label" innerRadius={48} outerRadius={70} stroke="none">
                {slices.map((slice) => (
                  <Cell key={slice.id} fill={slice.fill} />
                ))}
              </Pie>
              <Tooltip contentStyle={{ background: "var(--card)", border: "1px solid var(--border)", borderRadius: 12, color: "var(--text)" }} />
            </PieChart>
          </ResponsiveContainer>
          <p className="pointer-events-none absolute inset-0 grid place-items-center text-center">
            <span>
              <span className="block font-mono text-2xl">{total}</span>
              <span className="text-[11px] text-muted">shown</span>
            </span>
          </p>
        </div>
      )}
      <ul className="mt-2 space-y-1 text-xs">
        {slices.map((slice) => (
          <li key={slice.id} className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-sm" style={{ background: slice.fill }} />
              {slice.label}
            </span>
            <span className="font-mono">{slice.value}</span>
          </li>
        ))}
      </ul>
      <p className="sr-only">
        {total === 0 ? commandCopy.noStatus : slices.map((slice) => `${slice.label} ${slice.value}`).join(", ")}
      </p>
    </section>
  );
}
