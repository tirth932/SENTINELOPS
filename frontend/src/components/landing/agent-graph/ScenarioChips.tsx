"use client";

import type { Scenario } from "@/components/landing/agent-graph/config";
import { cn } from "@/lib/utils";

export function ScenarioChips({
  scenarios,
  value,
  onChange,
}: {
  scenarios: Scenario[];
  value: Scenario["id"];
  onChange: (id: Scenario["id"]) => void;
}) {
  return (
    <div role="radiogroup" aria-label="Investigation scenario" className="flex flex-wrap gap-2">
      {scenarios.map((scenario) => {
        const selected = scenario.id === value;
        return (
          <button
            key={scenario.id}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(scenario.id)}
            className={cn(
              "rounded-full border px-3 py-1.5 text-sm font-medium transition-[transform,border-color,background-color] duration-150",
              selected
                ? "border-accent bg-accent/15 text-[var(--ag-ink)]"
                : "border-[var(--ag-node-border)] bg-[var(--ag-node)] text-[var(--ag-muted)] hover:border-accent/60 hover:text-[var(--ag-ink)]",
            )}
          >
            {scenario.label}
          </button>
        );
      })}
    </div>
  );
}
