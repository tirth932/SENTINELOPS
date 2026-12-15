"use client";

import { useMemo, useState } from "react";
import { followUpCopy } from "@/lib/copy/follow-up";
import type { LogLine } from "@/lib/followup/parse-reply";
import { cn } from "@/lib/utils";

function levelClass(level: string): string {
  if (level === "ERROR" || level === "FATAL" || level === "CRITICAL") return "border-critical/40 bg-critical/10 text-critical";
  if (level === "WARNING") return "border-warning/40 bg-warning/10 text-warning";
  return "border-border bg-elevated text-muted";
}

export function LogTable({ lines }: { lines: LogLine[] }) {
  const [desc, setDesc] = useState(true);
  const rows = useMemo(() => {
    const copy = [...lines];
    copy.sort((a, b) => (desc ? b.time.localeCompare(a.time) : a.time.localeCompare(b.time)));
    return copy;
  }, [lines, desc]);
  if (!rows.length) return null;
  return (
    <div className="overflow-x-auto rounded-xl border border-border">
      <table className="w-full min-w-[640px] text-left text-xs">
        <thead className="text-[10px] uppercase tracking-[0.14em] text-muted">
          <tr>
            <th className="px-3 py-2">
              <button type="button" onClick={() => setDesc((value) => !value)}>
                {followUpCopy.time}
              </button>
            </th>
            <th className="px-3 py-2">{followUpCopy.level}</th>
            <th className="px-3 py-2">{followUpCopy.event}</th>
            <th className="px-3 py-2">{followUpCopy.fields}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((line) => {
            const duration = Number(line.fields.duration_ms);
            const threshold = Number(line.fields.threshold_ms);
            const ratio = duration > 0 && threshold > 0 ? duration / threshold : 0;
            return (
              <tr key={`${line.raw}-${line.evidenceId ?? ""}`} className="border-t border-border align-top">
                <td className="px-3 py-2 font-mono text-[11px] text-muted">{line.time}</td>
                <td className="px-3 py-2">
                  <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-medium", levelClass(line.level))}>{line.level}</span>
                  {line.count > 1 ? <span className="ml-1 text-muted">×{line.count}</span> : null}
                </td>
                <td className="px-3 py-2 font-mono">{line.event}</td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap gap-1">
                    {Object.entries(line.fields).map(([key, value]) => (
                      <span key={key} className="rounded-md bg-elevated px-1.5 py-0.5 font-mono text-[10px]">
                        {key}={value}
                      </span>
                    ))}
                  </div>
                  {ratio > 1 ? (
                    <div className="mt-2 max-w-[220px]">
                      <div className="h-1.5 overflow-hidden rounded-full bg-elevated">
                        <div className="h-full rounded-full bg-critical" style={{ width: `${Math.min(100, (ratio / 5) * 100)}%` }} />
                      </div>
                      <p className="mt-1 text-[10px] text-muted">
                        {ratio.toFixed(1)}x {followUpCopy.overThreshold}
                      </p>
                    </div>
                  ) : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
