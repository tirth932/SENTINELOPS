"use client";

import { useReducedMotion } from "framer-motion";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  type EdgeId,
  type EdgeVisual,
  type GraphChip,
  type NodeId,
  type NodeVisual,
  type Step,
  projectSteps,
} from "@/components/landing/agent-graph/config";

export type PlayerStatus = "idle" | "playing" | "paused" | "done";

export function useGraphPlayer(steps: Step[], enabled: boolean) {
  const reduced = useReducedMotion() ?? false;
  const stepsRef = useRef(steps);
  const elapsedRef = useRef(0);
  const indexRef = useRef(-1);
  const statusRef = useRef<PlayerStatus>("idle");
  const speedRef = useRef<1 | 2>(1);
  const enabledRef = useRef(enabled);
  const reducedRef = useRef(reduced);
  const rafRef = useRef(0);
  const lastRef = useRef<number | null>(null);
  const frameRef = useRef<(now: number) => void>(() => {});

  const [status, setStatus] = useState<PlayerStatus>("idle");
  const [speed, setSpeedState] = useState<1 | 2>(1);
  const [stepIndex, setStepIndex] = useState(-1);

  useEffect(() => {
    stepsRef.current = steps;
    enabledRef.current = enabled;
    reducedRef.current = reduced;
    speedRef.current = speed;
  }, [enabled, reduced, speed, steps]);

  const applyIndex = useCallback((index: number) => {
    indexRef.current = index;
    setStepIndex(index);
  }, []);

  const applyStatus = useCallback((next: PlayerStatus) => {
    statusRef.current = next;
    setStatus(next);
  }, []);

  const stop = useCallback(() => {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    rafRef.current = 0;
    lastRef.current = null;
  }, []);

  useEffect(() => {
    frameRef.current = (now: number) => {
      if (statusRef.current !== "playing") {
        rafRef.current = 0;
        return;
      }
      const previous = lastRef.current ?? now;
      lastRef.current = now;
      const running = !document.hidden && enabledRef.current;
      if (running) {
        elapsedRef.current += Math.min(48, now - previous) * speedRef.current;
        const list = stepsRef.current;
        const endAt = list.length ? list[list.length - 1].t + 1400 : 0;
        if (list.length && elapsedRef.current >= endAt) {
          elapsedRef.current = 0;
        }
        let nextIndex = -1;
        for (let i = 0; i < list.length; i += 1) {
          if (elapsedRef.current >= list[i].t) nextIndex = i;
        }
        if (nextIndex !== indexRef.current) applyIndex(nextIndex);
      }
      rafRef.current = requestAnimationFrame((time) => frameRef.current(time));
    };
  }, [applyIndex, applyStatus]);

  const kick = useCallback(() => {
    if (rafRef.current) return;
    lastRef.current = null;
    rafRef.current = requestAnimationFrame((time) => frameRef.current(time));
  }, []);

  const play = useCallback(() => {
    if (reducedRef.current) return;
    if (statusRef.current === "done") {
      elapsedRef.current = 0;
      applyIndex(-1);
    }
    applyStatus("playing");
    kick();
  }, [applyIndex, applyStatus, kick]);

  const pause = useCallback(() => {
    if (statusRef.current !== "playing") return;
    applyStatus("paused");
    stop();
  }, [applyStatus, stop]);

  const reset = useCallback(() => {
    stop();
    elapsedRef.current = 0;
    applyIndex(-1);
    applyStatus("idle");
  }, [applyIndex, applyStatus, stop]);

  const next = useCallback(() => {
    const last = stepsRef.current.length - 1;
    const n = Math.min(last, indexRef.current + 1);
    applyIndex(n);
    applyStatus(n >= last ? "done" : "paused");
  }, [applyIndex, applyStatus]);

  const setSpeed = useCallback((value: 1 | 2) => {
    speedRef.current = value;
    setSpeedState(value);
  }, []);

  useEffect(() => {
    if (enabled && !document.hidden && statusRef.current === "playing") kick();
    if (!enabled && statusRef.current === "playing") stop();
  }, [enabled, kick, stop]);

  useEffect(() => {
    const onVis = () => {
      if (!document.hidden && statusRef.current === "playing" && enabledRef.current) kick();
      if (document.hidden) stop();
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, [kick, stop]);

  useEffect(() => stop, [stop]);

  const projected = useMemo(() => projectSteps(steps, stepIndex), [steps, stepIndex]);

  return {
    status,
    speed,
    setSpeed,
    stepIndex,
    stepCount: steps.length,
    reduced,
    play,
    pause,
    reset,
    next,
    nodes: projected.nodes,
    edges: projected.edges,
    caption: stepIndex < 0 ? "" : projected.caption,
    round: projected.round,
    approvalWait: projected.approvalWait,
    ghost: projected.ghost,
    chip: projected.chip,
    burst: projected.burst,
  };
}

export type GraphPlayer = {
  status: PlayerStatus;
  speed: 1 | 2;
  stepIndex: number;
  stepCount: number;
  reduced: boolean;
  nodes: Record<NodeId, NodeVisual>;
  edges: Record<EdgeId, EdgeVisual>;
  caption: string;
  round: 1 | 2;
  approvalWait: boolean;
  ghost: boolean;
  chip: GraphChip | null;
  burst: NodeId | null;
};
