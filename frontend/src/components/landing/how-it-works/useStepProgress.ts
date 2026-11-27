"use client";

import { useReducedMotion, useScroll, type MotionValue } from "framer-motion";
import { useCallback, useEffect, useRef, useState } from "react";

export function useStepProgress(count: number) {
  const ref = useRef<HTMLElement>(null);
  const reduced = useReducedMotion() ?? false;
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end end"] });
  const [active, setActive] = useState(0);
  const [desktop, setDesktop] = useState(false);

  useEffect(() => {
    const query = window.matchMedia("(min-width: 1024px)");
    const sync = () => setDesktop(query.matches);
    sync();
    query.addEventListener("change", sync);
    return () => query.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    if (reduced || !desktop) return;
    const apply = () => {
      const el = ref.current;
      if (!el || el.offsetHeight < window.innerHeight) return;
      const start = window.scrollY + el.getBoundingClientRect().top;
      const distance = el.offsetHeight - window.innerHeight;
      const value = Math.min(1, Math.max(0, (window.scrollY - start) / distance));
      const next = Math.min(count - 1, Math.floor(value * count));
      setActive((current) => (current === next ? current : next));
    };
    apply();
    window.addEventListener("scroll", apply, { passive: true });
    window.addEventListener("resize", apply);
    return () => {
      window.removeEventListener("scroll", apply);
      window.removeEventListener("resize", apply);
    };
  }, [count, desktop, reduced]);

  const setStep = useCallback(
    (index: number) => {
      const clamped = Math.min(count - 1, Math.max(0, index));
      if (reduced || !desktop) {
        setActive(clamped);
        document.getElementById(`how-card-${clamped}`)?.scrollIntoView({
          behavior: reduced ? "auto" : "smooth",
          block: "center",
        });
        return;
      }
      const el = ref.current;
      if (!el) return;
      const start = window.scrollY + el.getBoundingClientRect().top;
      const distance = Math.max(0, el.offsetHeight - window.innerHeight);
      const target = (clamped + 0.08) / count;
      window.scrollTo({ top: start + distance * target, behavior: "smooth" });
    },
    [count, desktop, reduced],
  );

  const syncFromCard = useCallback(
    (index: number) => {
      if (desktop && !reduced) return;
      setActive((current) => (current === index ? current : index));
    },
    [desktop, reduced],
  );

  return { ref, active, setStep, syncFromCard, reduced, desktop, scrollYProgress, scrub: desktop && !reduced };
}

export type StepProgress = {
  scrollYProgress: MotionValue<number>;
  scrub: boolean;
};
