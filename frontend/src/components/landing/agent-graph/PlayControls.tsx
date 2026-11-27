"use client";

import { Pause, Play, RotateCcw, SkipForward } from "lucide-react";
import type { PlayerStatus } from "@/components/landing/agent-graph/useGraphPlayer";
import { Button } from "@/components/ui";
import { cn } from "@/lib/utils";

const legend = [
  { label: "Read-only agent", swatch: "bg-accent" },
  { label: "Reasoning step", swatch: "bg-accent-2" },
  { label: "Human gate", swatch: "bg-approval" },
  { label: "Writes to simulator", swatch: "bg-warning" },
  { label: "Memory", swatch: "bg-info" },
];

export function PlayControls({
  status,
  speed,
  reduced,
  progress,
  onPlay,
  onPause,
  onReset,
  onSpeed,
  onNext,
}: {
  status: PlayerStatus;
  speed: 1 | 2;
  reduced: boolean;
  progress: number;
  onPlay: () => void;
  onPause: () => void;
  onReset: () => void;
  onSpeed: (speed: 1 | 2) => void;
  onNext: () => void;
}) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {reduced ? (
          <Button type="button" size="sm" variant="quiet" onClick={onNext} disabled={status === "done"}>
            <SkipForward size={14} /> Next step
          </Button>
        ) : (
          <>
            <Button type="button" size="sm" variant="primary" onClick={onPlay} disabled={status === "playing"} aria-label="Play investigation">
              <Play size={14} /> Play investigation
            </Button>
            <Button type="button" size="sm" variant="quiet" onClick={onPause} disabled={status !== "playing"} aria-label="Pause">
              <Pause size={14} /> Pause
            </Button>
          </>
        )}
        <Button type="button" size="sm" variant="quiet" onClick={onReset} aria-label="Reset">
          <RotateCcw size={14} /> Reset
        </Button>
        {reduced ? null : (
          <div role="group" aria-label="Playback speed" className="inline-flex rounded-lg border border-[var(--ag-node-border)] bg-[var(--ag-node)] p-0.5">
            {([1, 2] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={speed === value}
                onClick={() => onSpeed(value)}
                className={cn(
                  "rounded-md px-2 py-1 text-xs font-semibold",
                  speed === value ? "bg-accent text-white" : "text-[var(--ag-muted)]",
                )}
              >
                {value}x
              </button>
            ))}
          </div>
        )}
        <ul className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] font-medium text-[var(--ag-muted)]" aria-label="Legend">
          {legend.map((item) => (
            <li key={item.label} className="inline-flex items-center gap-1.5">
              <span className={`h-2 w-2 rounded-full ${item.swatch}`} aria-hidden />
              {item.label}
            </li>
          ))}
        </ul>
      </div>
      <div className="h-1 overflow-hidden rounded-full bg-[color-mix(in_srgb,var(--ag-ink)_12%,transparent)]" aria-hidden>
        <div className="h-full origin-left bg-accent" style={{ transform: `scaleX(${progress})` }} />
      </div>
    </div>
  );
}
