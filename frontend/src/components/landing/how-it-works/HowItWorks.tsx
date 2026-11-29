"use client";

import { type KeyboardEvent, type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useInView, useTransform, type MotionValue } from "framer-motion";
import { Check, ChevronLeft, ChevronRight } from "lucide-react";
import { ApprovalStep } from "@/components/landing/how-it-works/ApprovalStep";
import { RichText, TechnicalDetail } from "@/components/landing/how-it-works/bits";
import { EvidenceStep } from "@/components/landing/how-it-works/EvidenceStep";
import { HypothesisStep } from "@/components/landing/how-it-works/HypothesisStep";
import { RecoveryStep } from "@/components/landing/how-it-works/RecoveryStep";
import { ReportStep } from "@/components/landing/how-it-works/ReportStep";
import { useStepProgress } from "@/components/landing/how-it-works/useStepProgress";
import { HOW_HEADING, HOW_STEPS, type HowStep, type StepId } from "@/lib/copy/how-it-works";
import { cn } from "@/lib/utils";

const visuals: Record<StepId, (props: { motionOn: boolean; showTechnical: boolean }) => ReactNode> = {
  evidence: (props) => <EvidenceStep {...props} />,
  cause: (props) => <HypothesisStep {...props} />,
  approve: (props) => <ApprovalStep {...props} />,
  check: (props) => <RecoveryStep {...props} />,
  report: (props) => <ReportStep {...props} />,
};

export function HowItWorks() {
  const { ref, active, setStep, syncFromCard, reduced, scrub, scrollYProgress } = useStepProgress(HOW_STEPS.length);
  const [visible, setVisible] = useState(true);
  const stageInView = useInView(ref, { amount: 0.15 });
  const motionOn = !reduced && visible && stageInView;
  const barScale = useTransform(scrollYProgress, [0, 1], [0.04, 1]);
  const step = HOW_STEPS[active] ?? HOW_STEPS[0];

  useEffect(() => {
    const onVis = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  useEffect(() => {
    if (!scrub) return;
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp" && event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      const target = event.target as HTMLElement | null;
      if (!target || target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable) return;
      const section = ref.current;
      if (!section) return;
      const rect = section.getBoundingClientRect();
      if (rect.top > window.innerHeight * 0.4 || rect.bottom < window.innerHeight * 0.6) return;
      event.preventDefault();
      const next = event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : -1;
      setStep(active + next);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, ref, scrub, setStep]);

  useEffect(() => {
    if (scrub) return;
    const nodes = HOW_STEPS.map((_, index) => document.getElementById(`how-card-${index}`)).filter((node): node is HTMLElement => Boolean(node));
    const observer = new IntersectionObserver(
      (entries) => {
        const best = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
        if (!best) return;
        const index = Number((best.target as HTMLElement).dataset.step);
        if (!Number.isNaN(index)) syncFromCard(index);
      },
      { threshold: [0.45, 0.7] },
    );
    nodes.forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, [scrub, syncFromCard]);

  const onKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp" && event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const target = event.target as HTMLElement;
    if (target.tagName === "INPUT" || target.tagName === "TEXTAREA") return;
    event.preventDefault();
    const next = event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : -1;
    setStep(active + next);
  };

  return (
    <section id="how" ref={ref} className="how-works how-tall relative lg:h-[500vh]" onKeyDown={onKeyDown}>
      <div className="how-pin mx-auto flex w-full max-w-[1200px] flex-col px-4 py-6 lg:sticky lg:top-16 lg:h-[calc(100svh-4.5rem)] lg:overflow-hidden lg:py-2">
        <header className="shrink-0">
          <p className="text-xs uppercase tracking-[0.18em] text-accent">{HOW_HEADING.eyebrow}</p>
          <h2 className="mt-1 max-w-3xl text-2xl font-semibold tracking-[-0.03em] text-[var(--hw-ink)] lg:text-3xl">{HOW_HEADING.title}</h2>
          <p className="mt-1 max-w-3xl text-sm leading-5 text-[var(--hw-muted)]">{HOW_HEADING.subcopy}</p>
        </header>
        <Controls
          active={active}
          count={HOW_STEPS.length}
          scrub={scrub}
          barScale={barScale}
          onStep={setStep}
          className="z-20 mt-4 lg:order-3 lg:mt-3"
        />
        <div className="mt-3 hidden min-h-0 flex-1 grid-cols-[minmax(220px,35%)_minmax(0,1fr)] gap-5 lg:grid">
          <Stepper active={active} onStep={setStep} />
          <div className="relative min-h-0">
            <div className="absolute inset-0">
              <Stage step={step} motionOn={motionOn} />
            </div>
          </div>
        </div>
        <div className="mt-4 space-y-5 lg:hidden">
          {HOW_STEPS.map((item, index) => (
            <article id={`how-card-${index}`} key={item.id} data-step={index} className="scroll-mt-28">
              <Stage step={item} motionOn={motionOn && active === index} stacked />
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

function Controls({
  active,
  count,
  scrub,
  barScale,
  onStep,
  className,
}: {
  active: number;
  count: number;
  scrub: boolean;
  barScale: MotionValue<number>;
  onStep: (index: number) => void;
  className?: string;
}) {
  const fill = (active + 1) / count;
  return (
    <div className={cn("shrink-0 rounded-2xl border border-[var(--hw-border)] bg-[var(--hw-card)]/90 px-3 py-2 backdrop-blur", className)}>
      <div className="flex items-center justify-between gap-3">
        <p className="font-mono text-xs font-semibold text-[var(--hw-ink)]">
          Step {active + 1} of {count}
        </p>
        <div className="flex gap-2">
          <button type="button" aria-label="Previous step" disabled={active === 0} onClick={() => onStep(active - 1)} className="inline-flex items-center gap-1 rounded-lg border border-[var(--hw-border)] px-2 py-1 text-xs font-semibold text-[var(--hw-ink)] disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]">
            <ChevronLeft size={14} /> Prev
          </button>
          <button type="button" aria-label="Next step" disabled={active === count - 1} onClick={() => onStep(active + 1)} className="inline-flex items-center gap-1 rounded-lg border border-[var(--hw-border)] px-2 py-1 text-xs font-semibold text-[var(--hw-ink)] disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]">
            Next <ChevronRight size={14} />
          </button>
        </div>
      </div>
      <div className="mt-2 h-1 overflow-hidden rounded-full bg-[color-mix(in_srgb,var(--hw-ink)_12%,transparent)]" aria-hidden>
        {scrub ? (
          <motion.div className="h-full origin-left bg-[linear-gradient(90deg,var(--accent),var(--accent-2))]" style={{ scaleX: barScale }} />
        ) : (
          <div className="h-full origin-left bg-[linear-gradient(90deg,var(--accent),var(--accent-2))]" style={{ transform: `scaleX(${fill})` }} />
        )}
      </div>
    </div>
  );
}

function Stepper({ active, onStep }: { active: number; onStep: (index: number) => void }) {
  return (
    <nav aria-label="Investigation steps" className="flex min-h-0 flex-col justify-center overflow-hidden pr-1">
      <ol>
        {HOW_STEPS.map((item, index) => {
          const state = index < active ? "done" : index === active ? "active" : "upcoming";
          const last = index === HOW_STEPS.length - 1;
          return (
            <li key={item.id} className="relative">
              {last ? null : (
                <span
                  aria-hidden
                  className={cn(
                    "absolute left-4 top-6 -bottom-6 w-0.5 -translate-x-1/2",
                    index < active ? "bg-[linear-gradient(180deg,var(--accent),var(--accent-2))]" : "bg-[var(--hw-border)]",
                  )}
                />
              )}
              <button
                type="button"
                onClick={() => onStep(index)}
                aria-current={state === "active" ? "step" : undefined}
                className="relative flex w-full items-start gap-3 py-1 pr-1 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
              >
                <span
                  className={cn(
                    "relative z-10 grid h-8 w-8 shrink-0 place-items-center rounded-full text-xs font-semibold",
                    state === "active" &&
                      (item.human
                        ? "bg-[linear-gradient(135deg,var(--approval),var(--accent-2))] text-white shadow-[0_0_0_4px_color-mix(in_srgb,var(--approval)_28%,transparent)]"
                        : "bg-[linear-gradient(135deg,var(--accent),var(--accent-2))] text-white shadow-[0_0_0_4px_color-mix(in_srgb,var(--accent)_28%,transparent)]"),
                    state === "done" && "bg-success text-white",
                    state === "upcoming" && "border border-[var(--hw-border)] bg-[var(--hw-card)] text-[var(--hw-muted)]",
                  )}
                >
                  {state === "done" ? <Check size={14} strokeWidth={2.5} /> : index + 1}
                </span>
                <span
                  className={cn(
                    "min-w-0 flex-1 rounded-xl px-2.5 py-1.5",
                    state === "active" && "bg-[var(--hw-card)] shadow-[inset_0_0_0_1px_var(--hw-border)]",
                  )}
                >
                  <span className="flex flex-wrap items-center gap-2">
                    <span className={cn("text-sm text-[var(--hw-ink)]", state === "active" ? "font-semibold" : "font-medium")}>{item.title}</span>
                    {item.human ? <span className="rounded-full bg-[var(--approval)] px-1.5 py-0.5 text-[10px] font-semibold text-white">Human</span> : null}
                  </span>
                  <span className="mt-0.5 block text-xs leading-5 text-[var(--hw-muted)]">{item.summary}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function Fitted({ children, watch, enabled }: { children: ReactNode; watch: string; enabled: boolean }) {
  const frame = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);

  useLayoutEffect(() => {
    if (!enabled) return;
    const frameEl = frame.current;
    const contentEl = content.current;
    if (!frameEl || !contentEl) return;
    const measure = () => {
      const available = frameEl.clientHeight;
      const needed = contentEl.offsetHeight;
      const next = available > 0 && needed > 0 ? Math.min(1, available / needed) : 1;
      setScale((current) => (Math.abs(current - next) < 0.01 ? current : next));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(frameEl);
    observer.observe(contentEl);
    return () => observer.disconnect();
  }, [enabled, watch]);

  if (!enabled) return children;

  return (
    <div ref={frame} className="h-full min-h-0 overflow-hidden">
      <div
        ref={content}
        style={{
          transform: `scale(${scale})`,
          transformOrigin: "top left",
          width: `${100 / scale}%`,
        }}
      >
        {children}
      </div>
    </div>
  );
}

function Stage({ step, motionOn, stacked = false }: { step: HowStep; motionOn: boolean; stacked?: boolean }) {
  return (
    <div
      className={cn(
        "relative min-h-0 overflow-hidden rounded-[24px] bg-[linear-gradient(150deg,color-mix(in_srgb,var(--accent)_55%,transparent),color-mix(in_srgb,var(--approval)_60%,transparent))] p-px",
        !stacked && "h-full",
      )}
    >
      <div className={cn("relative flex h-full min-h-0 flex-col rounded-[23px] bg-[var(--hw-canvas)]", stacked ? "max-h-none" : "max-h-full")}>
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0"
          style={{ backgroundImage: "radial-gradient(circle, var(--hw-grid) 1px, transparent 1.2px)", backgroundSize: "18px 18px" }}
        />
        <div aria-hidden className="pointer-events-none absolute -top-16 right-0 h-48 w-48 rounded-full bg-[color-mix(in_srgb,var(--approval)_35%,transparent)] blur-3xl" />
        <Fitted watch={`${step.id}-${motionOn}`} enabled={!stacked}>
          <div className="relative p-3 sm:p-4" aria-live={stacked ? undefined : "polite"}>
            <div className="flex items-start justify-between gap-3">
              <h3 className={cn("text-xl font-semibold tracking-tight text-[var(--hw-ink)]", step.human && "text-[var(--approval)]")}>{step.title}</h3>
              <span className="shrink-0 rounded-full border border-[var(--hw-border)] bg-[var(--hw-card)] px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--hw-muted)]">
                Simulated telemetry
              </span>
            </div>
            <StepBody step={step} motionOn={motionOn} />
          </div>
        </Fitted>
      </div>
    </div>
  );
}

function StepBody({ step, motionOn }: { step: HowStep; motionOn: boolean }) {
  const [openFor, setOpenFor] = useState(step.id);
  const [open, setOpen] = useState(false);
  if (openFor !== step.id) {
    setOpenFor(step.id);
    setOpen(false);
  }
  const Visual = visuals[step.id];
  return (
    <AnimatePresence mode="wait">
      <motion.div key={step.id} initial={motionOn ? { opacity: 0, y: 12 } : false} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.35, ease: "easeOut" }}>
        <div className="mt-3 lg:grid lg:grid-cols-[minmax(11rem,0.62fr)_minmax(0,1.38fr)] lg:items-start lg:gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--hw-muted)]">What happens</p>
            <p className="mt-1 text-sm leading-5 text-[var(--hw-ink)]">
              <RichText text={step.what} />
            </p>
            <p className="mt-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--hw-muted)]">Why it matters</p>
            <p className="mt-1 text-sm leading-5 text-[var(--hw-ink)]">
              <RichText text={step.why} />
            </p>
            <TechnicalDetail open={open} onToggle={() => setOpen((value) => !value)} code={step.technical} />
            <ul className="mt-2 flex flex-wrap gap-2">
              {step.chips.map((chip) => (
                <li key={chip} className={cn("rounded-full border px-2 py-1 text-[11px] font-semibold", step.human ? "border-[var(--approval)] text-[var(--approval)]" : "border-[var(--hw-border)] text-[var(--hw-ink)]")}>
                  {chip}
                </li>
              ))}
            </ul>
          </div>
          <div key={motionOn ? "playing" : "still"}>
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--hw-muted)]">What you see</p>
            <div className="mt-2">
              <Visual motionOn={motionOn} showTechnical={open} />
            </div>
          </div>
        </div>
      </motion.div>
    </AnimatePresence>
  );
}
