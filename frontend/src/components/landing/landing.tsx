"use client";

import { useInView, useReducedMotion } from "framer-motion";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AgentGraph } from "@/components/landing/agent-graph/AgentGraph";
import { BentoGrid } from "@/components/landing/bento/BentoGrid";
import { Finale } from "@/components/landing/cta/Finale";
import { EvaluationLab } from "@/components/landing/evaluation/EvaluationLab";
import { SiteFooter } from "@/components/landing/footer/SiteFooter";
import { HowItWorks } from "@/components/landing/how-it-works/HowItWorks";
import { HeroMock } from "@/components/landing/hero-mock";
import { Limits } from "@/components/landing/limits/Limits";
import { ServiceMap } from "@/components/landing/service-map/ServiceMap";
import { Button, ThemeToggle } from "@/components/ui";

const nav = [
  { href: "#how", label: "How it works" },
  { href: "#agents", label: "Agents" },
  { href: "#services", label: "Service map" },
  { href: "#evaluation", label: "Evaluation" },
  { href: "#security", label: "Security" },
];

const facts = ["Next.js", "FastAPI", "LangGraph", "Postgres + pgvector", "MCP"];

export function Landing() {
  return (
    <div className="text-text">
      <Navbar />
      <main>
        <Hero />
        <Marquee />
        <Proof />
        <HowItWorks />
        <AgentGraph />
        <BentoGrid />
        <ServiceMap />
        <EvaluationLab />
        <Limits />
        <Finale />
      </main>
      <SiteFooter />
    </div>
  );
}

function Navbar() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return (
    <header className={`sticky top-0 z-40 border-b transition-[height,background-color] duration-200 ${scrolled ? "border-border bg-bg/75 backdrop-blur-xl" : "border-transparent bg-transparent"}`}>
      <div className={`mx-auto flex max-w-[1200px] items-center gap-3 px-4 ${scrolled ? "h-14" : "h-16"}`}>
        <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-[linear-gradient(135deg,var(--btn-from),var(--btn-to))] text-[10px] text-white">SO</span>
          SentinelOps
        </Link>
        <nav className="ml-6 hidden items-center gap-5 text-sm text-muted lg:flex" aria-label="Page">
          {nav.map((item) => (
            <a key={item.href} href={item.href} className="hover:text-text">
              {item.label}
            </a>
          ))}
        </nav>
        <div className="ml-auto hidden items-center gap-2 sm:flex">
          <ThemeToggle />
          <Link href="/login" className="rounded-xl px-3 py-2 text-sm text-muted hover:text-text">
            Sign in
          </Link>
          <Button asChild>
            <Link href="/register">Create account</Link>
          </Button>
        </div>
        <button className="ml-auto rounded-lg p-2 lg:hidden" aria-label="Open menu" onClick={() => setOpen(true)}>
          Menu
        </button>
      </div>
      {open ? (
        <div className="border-t border-border bg-bg-secondary px-4 py-4 lg:hidden">
          <nav className="flex flex-col gap-3 text-sm" aria-label="Page">
            {nav.map((item) => (
              <a key={item.href} href={item.href} onClick={() => setOpen(false)}>
                {item.label}
              </a>
            ))}
            <Link href="/login">Sign in</Link>
            <Link href="/register">Create account</Link>
          </nav>
          <button className="mt-3 text-sm text-muted" onClick={() => setOpen(false)}>
            Close menu
          </button>
        </div>
      ) : null}
    </header>
  );
}

function Hero() {
  const words = "An investigation desk for incidents, not a chat window.".split(" ");
  return (
    <section className="mx-auto grid max-w-[1200px] items-center gap-12 px-4 pb-16 pt-10 lg:grid-cols-[1.05fr_0.95fr] lg:pb-28 lg:pt-16">
      <div>
        <p className="mb-5 inline-flex items-center gap-2 rounded-full border border-border bg-card/70 px-3 py-1 text-xs text-muted">
          <span className="h-1.5 w-1.5 rounded-full bg-accent" />
          Simulated telemetry · Human-approved remediation
        </p>
        <h1 className="display max-w-xl">
          {words.map((word, index) => (
            <span
              key={`${word}-${index}`}
              className={`word-rise inline-block ${index < 3 ? "gradient-text" : ""}`}
              style={{ animationDelay: `${index * 40}ms` }}
            >
              {word}{" "}
            </span>
          ))}
        </h1>
        <p className="mt-5 max-w-xl text-base leading-7 text-muted">
          SentinelOps runs a bounded multi-agent workflow over simulated telemetry. Specialists call tools, a verifier can reject a weak cause, and nothing is remediated until a person approves it.
        </p>
        <div className="mt-7 flex flex-wrap gap-3">
          <Button asChild>
            <Link href="/register">
              Open the console <ArrowRight size={16} />
            </Link>
          </Button>
          <Button asChild variant="quiet">
            <Link href="/login?demo=1">Use the demo account</Link>
          </Button>
        </div>
        <p className="mt-3 font-mono text-xs text-muted">demo@sentinelops.dev · SentinelDemo!2026</p>
        <ul className="mt-6 flex flex-wrap gap-x-4 gap-y-2 text-xs uppercase tracking-[0.14em] text-muted">
          {facts.map((fact) => (
            <li key={fact}>{fact}</li>
          ))}
        </ul>
      </div>
      <HeroMock />
    </section>
  );
}

function Marquee() {
  const items = ["Real tool calls", "Approval gate", "Honest recovery", "Evidence-cited findings", "Untrusted logs", "Simulated telemetry"];
  const row = [...items, ...items];
  return (
    <div className="overflow-hidden border-y border-border py-3">
      <div className="marquee-track flex w-max gap-8 px-4 text-xs uppercase tracking-[0.18em] text-muted">
        {row.map((item, index) => (
          <span key={`${item}-${index}`}>{item}</span>
        ))}
      </div>
    </div>
  );
}

const proof = [
  { value: 12, label: "scenarios" },
  { value: 8, label: "read tools" },
  { value: 4, label: "gated write tools" },
  { value: 2, label: "verifier rounds max" },
];

function Proof() {
  return (
    <section className="mx-auto grid max-w-[1200px] gap-4 px-4 py-20 sm:grid-cols-2 lg:grid-cols-4 lg:py-28">
      {proof.map((item) => (
        <article key={item.label} className="rounded-3xl border border-border bg-card/70 p-5">
          <Counter value={item.value} />
          <p className="mt-2 text-sm text-muted">{item.label}</p>
        </article>
      ))}
    </section>
  );
}

function Counter({ value }: { value: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const reduced = useReducedMotion();
  const [current, setCurrent] = useState(reduced ? value : 0);
  useEffect(() => {
    if (!inView || reduced) return;
    const start = performance.now();
    let frame = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / 800);
      setCurrent(Math.round(value * (1 - (1 - t) ** 3)));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [inView, reduced, value]);
  return (
    <span ref={ref} className="font-mono text-4xl tracking-tight">
      {current}
    </span>
  );
}
