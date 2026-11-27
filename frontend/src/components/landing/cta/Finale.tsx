"use client";

import { ArrowRight, Copy } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui";
import { ctaChips, ctaSection } from "@/lib/copy/landing";

export function Finale() {
  const [open, setOpen] = useState(false);
  const [shift, setShift] = useState({ x: 0, y: 0 });
  return (
    <section className="lower-landing px-5 py-24 sm:px-8 lg:py-32">
      <div className="mx-auto max-w-[1200px]">
        <div
          className="relative overflow-visible px-1 py-12"
          onMouseMove={(event) => {
            const bounds = event.currentTarget.getBoundingClientRect();
            setShift({
              x: (event.clientX - bounds.left - bounds.width / 2) / 30,
              y: (event.clientY - bounds.top - bounds.height / 2) / 30,
            });
          }}
        >
          <span className="absolute left-3 top-1 z-20 sm:left-8" style={{ transform: `translate(${shift.x}px, ${shift.y}px)` }}>
            <StatusChip>{ctaChips[0]}</StatusChip>
          </span>
          <span className="absolute right-3 top-1 z-20 sm:right-10" style={{ transform: `translate(${-shift.x}px, ${shift.y}px)` }}>
            <StatusChip delay="1s">{ctaChips[1]}</StatusChip>
          </span>
          <span
            className="absolute bottom-1 left-1/2 z-20"
            style={{ transform: `translate(calc(-50% + ${shift.x}px), ${-shift.y}px)` }}
          >
            <StatusChip delay="1.6s">{ctaChips[2]}</StatusChip>
          </span>
          <div className="relative overflow-hidden rounded-[1.7rem] p-px">
            <div
              aria-hidden
              className="ll-spin pointer-events-none absolute left-1/2 top-1/2 h-[160%] w-[160%] bg-[conic-gradient(from_90deg,var(--accent),var(--accent-2),var(--approval),var(--accent))]"
            />
            <div className="relative overflow-hidden rounded-[1.65rem] bg-[var(--ll-card)] px-6 py-16 text-center sm:px-12">
              <div
                aria-hidden
                className="pointer-events-none absolute inset-0 opacity-80"
                style={{
                  background:
                    "radial-gradient(520px circle at 20% 0%, color-mix(in srgb, var(--accent) 28%, transparent), transparent 55%), radial-gradient(420px circle at 90% 80%, color-mix(in srgb, var(--approval) 22%, transparent), transparent 50%)",
                }}
              />
              <div className="relative">
                <p className="text-xs font-medium uppercase tracking-[0.18em] text-accent">{ctaSection.eyebrow}</p>
                <h2 className="mt-3 bg-[linear-gradient(120deg,var(--accent),var(--accent-2),var(--approval))] bg-clip-text text-4xl font-semibold tracking-[-0.04em] text-transparent sm:text-6xl">
                  {ctaSection.heading}
                </h2>
                <p className="mx-auto mt-4 max-w-xl text-base leading-7 text-[var(--ll-muted)]">{ctaSection.subcopy}</p>
                <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                  <Button asChild className="shadow-[0_0_32px_color-mix(in_srgb,var(--accent)_35%,transparent)]">
                    <Link href="/register" className="group">
                      {ctaSection.primary}
                      <ArrowRight size={16} className="transition-transform group-hover:translate-x-0.5" />
                    </Link>
                  </Button>
                  <Button type="button" variant="quiet" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
                    {ctaSection.secondary}
                  </Button>
                </div>
                {open ? (
                  <div className="mx-auto mt-4 max-w-sm rounded-2xl border border-[var(--ll-border)] bg-[var(--ll-tint)] p-4 text-left text-sm">
                    <Credential label="Email" value={ctaSection.email} />
                    <Credential label="Password" value={ctaSection.password} />
                    <p className="mt-3 text-[var(--ll-muted)]">{ctaSection.demoHint}</p>
                  </div>
                ) : null}
                <p className="mt-4 text-sm text-[var(--ll-muted)]">{ctaSection.reassurance}</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function StatusChip({ children, delay }: { children: string; delay?: string }) {
  return (
    <span
      className="ll-float inline-flex items-center gap-2 rounded-full border border-[var(--ll-border)] bg-[var(--ll-tint)] px-3 py-1.5 text-xs font-medium text-[var(--ll-ink)] shadow-[0_10px_28px_rgba(0,0,0,0.35)]"
      style={{ animationDelay: delay }}
    >
      <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
      {children}
    </span>
  );
}

function Credential({ label, value }: { label: string; value: string }) {
  return (
    <div className="mt-2 flex items-center justify-between gap-3">
      <span>
        <span className="block text-xs text-[var(--ll-muted)]">{label}</span>
        <span className="font-mono text-xs">{value}</span>
      </span>
      <button
        type="button"
        aria-label={`Copy ${label}`}
        className="rounded-lg border border-[var(--ll-border)] p-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
        onClick={() => {
          void navigator.clipboard.writeText(value).then(
            () => toast.success(`${label} copied`),
            () => toast.error("Could not copy"),
          );
        }}
      >
        <Copy size={14} />
      </button>
    </div>
  );
}
