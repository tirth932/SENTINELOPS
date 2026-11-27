"use client";

import { motion, useInView, useReducedMotion } from "framer-motion";
import { type CSSProperties, type ReactNode, type RefObject, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

export function useLiveMotion(ref: RefObject<Element | null>) {
  const reduced = useReducedMotion() ?? false;
  const inView = useInView(ref, { amount: 0.12 });
  const [pageVisible, setPageVisible] = useState(true);
  useEffect(() => {
    const onVis = () => setPageVisible(document.visibilityState === "visible");
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);
  return !reduced && inView && pageVisible;
}

export function Reveal({
  index,
  className,
  children,
}: {
  index: number;
  className?: string;
  children: ReactNode;
}) {
  const reduced = useReducedMotion();
  if (reduced) return <div className={className}>{children}</div>;
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 12 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "0px 0px -8% 0px" }}
      transition={{ duration: 0.45, delay: Math.min(index, 8) * 0.05, ease: "easeOut" }}
    >
      {children}
    </motion.div>
  );
}

export function SectionHeading({
  eyebrow,
  heading,
  subcopy,
  align = "center",
}: {
  eyebrow: string;
  heading: string;
  subcopy: string;
  align?: "center" | "left";
}) {
  return (
    <header className={cn("max-w-3xl", align === "center" ? "mx-auto text-center" : "text-left")}>
      <p className="text-xs font-medium uppercase tracking-[0.18em] text-accent">{eyebrow}</p>
      <h2 className="mt-3 text-3xl font-semibold tracking-[-0.03em] text-[var(--ll-ink)] sm:text-4xl">{heading}</h2>
      <p className="mt-3 text-base leading-7 text-[var(--ll-muted)]">{subcopy}</p>
    </header>
  );
}

export function GlassCard({
  className,
  children,
  spot,
}: {
  className?: string;
  children: ReactNode;
  spot?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  return (
    <div
      ref={ref}
      onMouseMove={(event) => {
        const bounds = ref.current?.getBoundingClientRect();
        if (!bounds || !ref.current) return;
        ref.current.style.setProperty("--sx", `${event.clientX - bounds.left}px`);
        ref.current.style.setProperty("--sy", `${event.clientY - bounds.top}px`);
      }}
      style={{ "--ll-spot": spot ?? "var(--accent)" } as CSSProperties}
      className={cn(
        "group relative h-full rounded-3xl p-px transition-transform duration-200 hover:-translate-y-0.5",
        "bg-[linear-gradient(180deg,color-mix(in_srgb,white_62%,transparent),var(--ll-border))]",
        className,
      )}
    >
      <div className="relative h-full overflow-hidden rounded-[calc(1.5rem-1px)] bg-[var(--ll-card)] p-5 shadow-[inset_0_1px_0_var(--ll-highlight)]">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-200 group-hover:opacity-100"
          style={{
            background:
              "radial-gradient(420px circle at var(--sx, 50%) var(--sy, 0px), color-mix(in srgb, var(--ll-spot) 24%, transparent), transparent 46%)",
          }}
        />
        <div className="relative h-full">{children}</div>
      </div>
    </div>
  );
}
