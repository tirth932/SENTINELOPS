"use client";

import { motion, useReducedMotion } from "framer-motion";
import { MousePointer2 } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import {
  AMBIENT_EDGES,
  DESKTOP_LAYOUT,
  FLOW_LIST,
  GRAPH_SUMMARY,
  MOBILE_LAYOUT,
  NODE_ORDER,
  NODES,
  SCENARIOS,
  type Layout,
  type NodeId,
  type Scenario,
} from "@/components/landing/agent-graph/config";
import { GraphEdge } from "@/components/landing/agent-graph/GraphEdge";
import { GraphNode } from "@/components/landing/agent-graph/GraphNode";
import { NodeDetailsPanel } from "@/components/landing/agent-graph/NodeDetailsPanel";
import { PlayControls } from "@/components/landing/agent-graph/PlayControls";
import { ScenarioChips } from "@/components/landing/agent-graph/ScenarioChips";
import { useGraphPlayer } from "@/components/landing/agent-graph/useGraphPlayer";

const zoneFill = {
  neutral: "color-mix(in srgb, var(--accent) 10%, transparent)",
  decide: "color-mix(in srgb, var(--accent-2) 9%, transparent)",
  act: "color-mix(in srgb, var(--warning) 9%, transparent)",
  learn: "color-mix(in srgb, var(--info) 10%, transparent)",
  violet: "color-mix(in srgb, var(--approval) 20%, transparent)",
} as const;

const zoneStroke = {
  neutral: "color-mix(in srgb, var(--accent) 32%, transparent)",
  decide: "color-mix(in srgb, var(--accent-2) 28%, transparent)",
  act: "color-mix(in srgb, var(--warning) 32%, transparent)",
  learn: "color-mix(in srgb, var(--info) 30%, transparent)",
  violet: "color-mix(in srgb, var(--approval) 62%, transparent)",
} as const;

function place(box: { x: number; y: number; w: number; h: number }, frame: { width: number; height: number }): CSSProperties {
  return {
    left: `${(box.x / frame.width) * 100}%`,
    top: `${(box.y / frame.height) * 100}%`,
    width: `${(box.w / frame.width) * 100}%`,
    height: `${(box.h / frame.height) * 100}%`,
  };
}

function Diagram({
  layout,
  scenario,
  selected,
  status,
  nodes,
  edges,
  round,
  approvalWait,
  ghost,
  burst,
  animate,
  reduced,
  onSelect,
  onPreview,
}: {
  layout: Layout;
  scenario: Scenario;
  selected: NodeId;
  status: "idle" | "playing" | "paused" | "done";
  nodes: ReturnType<typeof useGraphPlayer>["nodes"];
  edges: ReturnType<typeof useGraphPlayer>["edges"];
  round: 1 | 2;
  approvalWait: boolean;
  ghost: boolean;
  burst: NodeId | null;
  animate: boolean;
  reduced: boolean;
  onSelect: (id: NodeId) => void;
  onPreview: (id: NodeId | null) => void;
}) {
  const approval = layout.nodes.approval;
  const frame = { width: layout.width, height: layout.height };
  const cursorFrom = {
    left: `${((approval.x + approval.w - 28) / frame.width) * 100}%`,
    top: `${((approval.y + 8) / frame.height) * 100}%`,
  };
  const cursorTo = {
    left: `${((approval.x + approval.w / 2 - 6) / frame.width) * 100}%`,
    top: `${((approval.y + approval.h - 10) / frame.height) * 100}%`,
  };
  const showRound = status !== "idle";

  return (
    <div className="rounded-[24px] bg-[linear-gradient(150deg,color-mix(in_srgb,var(--accent)_70%,transparent),color-mix(in_srgb,var(--approval)_75%,transparent),color-mix(in_srgb,var(--ag-ink)_38%,transparent))] p-px shadow-[0_18px_50px_rgba(11,18,32,0.08)]">
      <div className="relative overflow-hidden rounded-[23px] bg-[var(--ag-canvas)] p-2 sm:p-3">
        <div className="relative w-full" style={{ aspectRatio: `${frame.width} / ${frame.height}`, containerType: "inline-size" }}>
          <div className="absolute inset-0" style={{ fontSize: `calc(100cqi / ${frame.width} * 16)` }}>
          <div
            className="absolute inset-0"
            aria-hidden
            style={{
              backgroundImage: "radial-gradient(circle, var(--ag-grid) 1.1px, transparent 1.2px)",
              backgroundSize: "18px 18px",
            }}
          />
          <div
            className="pointer-events-none absolute rounded-full blur-3xl"
            aria-hidden
            style={{
              ...place(
                {
                  x: approval.x + approval.w / 2 - 120,
                  y: approval.y + approval.h / 2 - 80,
                  w: 280,
                  h: 200,
                },
                frame,
              ),
              background: "color-mix(in srgb, var(--approval) 42%, transparent)",
              opacity: 0.55,
            }}
          />
          <svg
            viewBox={`0 0 ${frame.width} ${frame.height}`}
            preserveAspectRatio="none"
            className="absolute inset-0 h-full w-full font-sans"
            role="img"
            aria-label={GRAPH_SUMMARY}
          >
            {layout.zones.map((zone) => (
              <g key={zone.id}>
                <rect
                  x={zone.x}
                  y={zone.y}
                  width={zone.w}
                  height={zone.h}
                  rx={18}
                  fill={zoneFill[zone.tone]}
                  stroke={zoneStroke[zone.tone]}
                />
                <text
                  x={zone.labelX ?? zone.x + 12}
                  y={zone.labelY ?? zone.y + 18}
                  fill="var(--ag-muted)"
                  fontSize="11"
                  fontWeight={650}
                  letterSpacing="0.12em"
                >
                  {zone.label.toUpperCase()}
                </text>
              </g>
            ))}
            <line
              x1={layout.gateLine.x1}
              y1={layout.gateLine.y1}
              x2={layout.gateLine.x2}
              y2={layout.gateLine.y2}
              stroke="var(--approval)"
              strokeWidth={1.5}
              strokeDasharray="4 5"
            />
            {layout.edges.map((edge) => {
              const fromNode = nodes[edge.from];
              const toNode = nodes[edge.to];
              const visual = edges[edge.id];
              const dimmed = fromNode === "skipped" || toNode === "skipped";
              const ambient = status === "idle" && AMBIENT_EDGES.includes(edge.id);
              const showPackets = animate && !reduced && (visual === "active" || ambient);
              return (
                <GraphEdge
                  key={edge.id}
                  edge={edge}
                  from={layout.nodes[edge.from]}
                  to={layout.nodes[edge.to]}
                  sourceKind={NODES[edge.from].kind}
                  visual={visual}
                  dimmed={dimmed}
                  showPackets={showPackets}
                  reduced={reduced}
                  packetDur={ambient ? "4.8s" : "1.25s"}
                  layoutId={layout.id}
                />
              );
            })}
          </svg>
          {NODE_ORDER.map((id) => {
            const node = NODES[id];
            return (
              <GraphNode
                key={id}
                node={node}
                box={layout.nodes[id]}
                frame={frame}
                visual={nodes[id]}
                selected={selected === id}
                spotlight={scenario.spotlight.includes(id)}
                reduced={reduced}
                pulse={id === "approval" && (status === "idle" || nodes[id] === "active" || approvalWait)}
                waiting={id === "approval" && approvalWait}
                chip={scenario.introChip?.nodeId === id ? scenario.introChip : null}
                burst={burst === id}
                roundLabel={id === "verifier" && showRound ? `Round ${round}/2` : null}
                onSelect={onSelect}
                onPreview={onPreview}
              />
            );
          })}
          {ghost && animate && !reduced ? (
            <motion.div
              className="pointer-events-none absolute z-30 text-[var(--ag-ink)]"
              initial={{ ...cursorFrom, opacity: 0 }}
              animate={{ ...cursorTo, opacity: 1 }}
              transition={{ duration: 0.7, ease: "easeInOut" }}
            >
              <MousePointer2 size={18} fill="currentColor" />
            </motion.div>
          ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}

export function AgentGraph() {
  const sectionRef = useRef<HTMLElement>(null);
  const [inView, setInView] = useState(false);
  const prefersReduced = useReducedMotion();
  const [scenarioId, setScenarioId] = useState<Scenario["id"]>("bad_deploy");
  const [selected, setSelected] = useState<NodeId>("approval");
  const [preview, setPreview] = useState<NodeId | null>(null);
  const [viewport, setViewport] = useState<"pending" | "desktop" | "mobile">("pending");
  const [detailsOpen, setDetailsOpen] = useState(false);
  const scenarioWas = useRef(scenarioId);
  const userPaused = useRef(false);
  const scenario = SCENARIOS.find((item) => item.id === scenarioId) ?? SCENARIOS[0];
  const player = useGraphPlayer(scenario.steps, inView);
  const { play, reset } = player;
  const reduced = Boolean(prefersReduced) || player.reduced;
  const shown = preview ?? selected;
  const progress = player.stepIndex < 0 ? 0 : (player.stepIndex + 1) / player.stepCount;

  useEffect(() => {
    const query = window.matchMedia("(min-width: 1024px)");
    const sync = () => setViewport(query.matches ? "desktop" : "mobile");
    sync();
    query.addEventListener("change", sync);
    return () => query.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    const element = sectionRef.current;
    if (!element) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        setInView(entry.isIntersecting && entry.intersectionRatio > 0);
      },
      { threshold: [0, 0.05, 0.2] },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (scenarioWas.current === scenario.id) return;
    scenarioWas.current = scenario.id;
    reset();
  }, [scenario.id, reset]);

  useEffect(() => {
    if (!inView || prefersReduced !== false || userPaused.current) return;
    if (player.status === "idle" || player.status === "done") play();
  }, [inView, prefersReduced, player.status, play]);

  return (
    <section id="agents" ref={sectionRef} className="agent-graph mx-auto max-w-[1200px] px-4 pt-20 pb-28 lg:py-28">
      <p className="text-xs uppercase tracking-[0.18em] text-accent">Agent graph</p>
      <h2 className="mt-3 max-w-3xl text-3xl font-semibold tracking-[-0.03em] text-[var(--ag-ink)] md:text-4xl">The approval node is the gate.</h2>
      <p className="mt-3 max-w-3xl text-base leading-7 text-[var(--ag-muted)]">
        Every step is a real node in a LangGraph workflow. Specialists can only read. Nothing changes until a person approves.
      </p>
      <div className="mt-6">
        <ScenarioChips scenarios={SCENARIOS} value={scenario.id} onChange={setScenarioId} />
      </div>
      <div className="mt-4">
        <PlayControls
          status={player.status}
          speed={player.speed}
          reduced={reduced}
          progress={progress}
          onPlay={() => {
            userPaused.current = false;
            player.play();
          }}
          onPause={() => {
            userPaused.current = true;
            player.pause();
          }}
          onReset={() => {
            userPaused.current = false;
            player.reset();
          }}
          onSpeed={player.setSpeed}
          onNext={player.next}
        />
      </div>
      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0">
          <div className="hidden lg:block">
            <Diagram
              layout={DESKTOP_LAYOUT}
              scenario={scenario}
              selected={selected}
              status={player.status}
              nodes={player.nodes}
              edges={player.edges}
              round={player.round}
              approvalWait={player.approvalWait}
              ghost={player.ghost}
              burst={player.burst}
              animate={inView && viewport !== "mobile"}
              reduced={reduced}
              onSelect={(id) => {
                setSelected(id);
                setPreview(null);
                setDetailsOpen(true);
              }}
              onPreview={setPreview}
            />
          </div>
          <div className="lg:hidden">
            <Diagram
              layout={MOBILE_LAYOUT}
              scenario={scenario}
              selected={selected}
              status={player.status}
              nodes={player.nodes}
              edges={player.edges}
              round={player.round}
              approvalWait={player.approvalWait}
              ghost={player.ghost}
              burst={player.burst}
              animate={inView && viewport === "mobile"}
              reduced={reduced}
              onSelect={(id) => {
                setSelected(id);
                setPreview(null);
                setDetailsOpen(true);
              }}
              onPreview={setPreview}
            />
          </div>
          <p className="mt-3 min-h-12 text-sm leading-6 text-[var(--ag-ink)]" aria-live="polite">
            {player.caption || scenario.idleCaption}
          </p>
          <ol className="sr-only">
            {FLOW_LIST.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </div>
        <aside
          aria-label="Node details"
          className="z-30 max-lg:fixed max-lg:inset-x-0 max-lg:bottom-0 max-lg:px-3 max-lg:pb-3 lg:sticky lg:top-24"
        >
          <button
            type="button"
            className="mb-2 flex w-full items-center justify-between rounded-2xl border border-[var(--ag-node-border)] bg-[var(--ag-node)] px-4 py-2.5 text-left shadow-[0_10px_30px_rgba(11,18,32,0.16)] lg:hidden"
            aria-expanded={detailsOpen}
            onClick={() => setDetailsOpen((open) => !open)}
          >
            <span>
              <span className="block text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--ag-muted)]">Node details</span>
              <span className="text-sm font-semibold text-[var(--ag-ink)]">{NODES[shown].title}</span>
            </span>
            <span className="text-xs font-semibold text-[var(--accent)]">{detailsOpen ? "Hide" : "Show"}</span>
          </button>
          <div className={detailsOpen ? undefined : "max-lg:hidden"}>
            <NodeDetailsPanel node={NODES[shown]} />
          </div>
        </aside>
      </div>
    </section>
  );
}
