"use client";

import { Database, Fingerprint, FlaskConical, Lock, Network, Search, ShieldCheck, Split, UserX } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { limitGroups, limitsSection } from "@/lib/copy/landing";
import { Reveal } from "@/components/landing/shared";

const icons: LucideIcon[] = [FlaskConical, Fingerprint, FlaskConical, Split, Search, UserX, Network, Database, Lock];

export function Limits() {
  const rows = limitGroups.map((group, groupIndex) => {
    const start = limitGroups.slice(0, groupIndex).reduce((sum, entry) => sum + entry.items.length, 0);
    return {
      label: group.label,
      items: group.items.map((item, index) => ({ item, icon: icons[start + index] ?? ShieldCheck })),
    };
  });
  return (
    <section id={limitsSection.id} className="lower-landing px-5 py-24 sm:px-8 lg:py-32">
      <div className="mx-auto max-w-[1200px]">
        <Reveal index={0}>
          <div className="rounded-3xl border border-[var(--ll-border)] bg-[var(--ll-card)] p-6 shadow-[inset_0_1px_0_var(--ll-highlight)] sm:p-10">
            <ShieldCheck className="text-accent" />
            <p className="mt-4 text-xs font-medium uppercase tracking-[0.18em] text-accent">{limitsSection.eyebrow}</p>
            <h2 className="mt-3 max-w-[22ch] text-3xl font-semibold tracking-[-0.03em] sm:max-w-3xl sm:text-4xl">
              {limitsSection.heading}
            </h2>
            <p className="mt-3 max-w-[70ch] text-base leading-7 text-[var(--ll-muted)]">{limitsSection.intro}</p>
            <div className="mt-8 space-y-8">
              {rows.map((group) => (
                <div key={group.label}>
                  <h3 className="text-xs font-medium uppercase tracking-[0.16em] text-[var(--ll-muted)]">{group.label}</h3>
                  <ul className="mt-4 grid gap-3 md:grid-cols-2">
                    {group.items.map(({ item, icon: Icon }) => (
                      <li key={item.title} className="flex gap-3 rounded-2xl border border-[var(--ll-border)] bg-[var(--ll-tint)] p-4">
                        <Icon size={18} className="mt-0.5 shrink-0 text-accent" />
                        <span className="max-w-[70ch]">
                          <span className="block font-medium">{item.title}</span>
                          <span className="mt-1 block text-sm leading-6 text-[var(--ll-muted)]">{item.body}</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
