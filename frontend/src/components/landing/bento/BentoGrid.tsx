"use client";

import { CheckCheck, FileSearch, LockKeyhole, ScrollText, Server, Shield, Stethoscope } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useRef } from "react";
import { featureCopy, bentoSection, type FeatureId } from "@/lib/copy/landing";
import { GlassCard, Reveal, SectionHeading, useLiveMotion } from "@/components/landing/shared";
import { featureLayout } from "./features";
import { ApprovalVisual, InjectionVisual, McpVisual, MemoryVisual, RecoveryVisual, ReportVisual, ToolVisual } from "./visuals";

const icons: Record<FeatureId, LucideIcon> = {
  tools: FileSearch,
  approval: Shield,
  recovery: Stethoscope,
  injection: ScrollText,
  memory: LockKeyhole,
  reports: CheckCheck,
  mcp: Server,
};

function Visual({ id, live }: { id: FeatureId; live: boolean }) {
  if (id === "tools") return <ToolVisual live={live} />;
  if (id === "approval") return <ApprovalVisual live={live} />;
  if (id === "recovery") return <RecoveryVisual live={live} />;
  if (id === "injection") return <InjectionVisual live={live} />;
  if (id === "memory") return <MemoryVisual />;
  if (id === "reports") return <ReportVisual live={live} />;
  return <McpVisual />;
}

export function BentoGrid() {
  const ref = useRef<HTMLElement>(null);
  const live = useLiveMotion(ref);
  return (
    <section id={bentoSection.id} ref={ref} className={`lower-landing px-5 py-24 sm:px-8 lg:py-32 ${live ? "" : "ll-paused"}`}>
      <div className="mx-auto max-w-[1200px]">
        <Reveal index={0}>
          <SectionHeading eyebrow={bentoSection.eyebrow} heading={bentoSection.heading} subcopy={bentoSection.subcopy} />
        </Reveal>
        <div className="mt-12 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-12">
          {featureLayout.map((feature, index) => {
            const Icon = icons[feature.id];
            const copy = featureCopy[feature.id];
            return (
              <Reveal key={feature.id} index={index + 1} className={`h-full ${feature.span}`}>
                <div id={feature.id === "mcp" ? "mcp" : undefined} className="h-full">
                <GlassCard spot={feature.spot} className="h-full">
                  <div className="flex h-full flex-col">
                    <span
                      className="grid h-10 w-10 place-items-center rounded-xl"
                      style={{ background: `color-mix(in srgb, ${feature.spot} 16%, transparent)`, color: feature.spot }}
                    >
                      <Icon size={18} />
                    </span>
                    <h3 className="mt-4 text-lg font-semibold">{copy.title}</h3>
                    <p className="mt-2 text-sm leading-6 text-[var(--ll-muted)]">{copy.body}</p>
                    <Visual id={feature.id} live={live} />
                  </div>
                </GlassCard>
                </div>
              </Reveal>
            );
          })}
        </div>
      </div>
    </section>
  );
}
