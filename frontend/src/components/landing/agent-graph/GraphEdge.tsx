"use client";

import type { Box, EdgeVisual, LayoutEdge, NodeKind } from "@/components/landing/agent-graph/config";
import { KIND_COLOR } from "@/components/landing/agent-graph/config";
import { buildEdge } from "@/components/landing/agent-graph/geometry";

export function GraphEdge({
  edge,
  from,
  to,
  sourceKind,
  visual,
  dimmed,
  showPackets,
  reduced,
  packetDur,
  layoutId,
}: {
  edge: LayoutEdge;
  from: Box;
  to: Box;
  sourceKind: NodeKind;
  visual: EdgeVisual;
  dimmed: boolean;
  showPackets: boolean;
  reduced: boolean;
  packetDur: string;
  layoutId: string;
}) {
  const built = buildEdge(from, to, edge);
  const color = KIND_COLOR[sourceKind];
  const gradId = `ag-${layoutId}-${edge.id}`;
  const active = visual === "active";
  const done = visual === "done";
  const label = edge.hideLabel ? undefined : edge.label;
  const labelWidth = label ? Math.max(64, label.length * 6.7 + 18) : 0;

  return (
    <g>
      <defs>
        <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor={color} stopOpacity="0.35" />
          <stop offset="50%" stopColor={color} stopOpacity="1" />
          <stop offset="100%" stopColor={color} stopOpacity="0.8" />
        </linearGradient>
      </defs>
      <path
        d={built.d}
        fill="none"
        stroke={active || done ? `url(#${gradId})` : "color-mix(in srgb, var(--ag-ink) 34%, transparent)"}
        strokeWidth={active ? 2.4 : 1.6}
        strokeLinecap="round"
        className={!edge.dashed && active && !reduced ? "agent-draw" : undefined}
        strokeDasharray={edge.dashed ? "7 7" : 1}
        pathLength={edge.dashed ? undefined : 1}
        strokeDashoffset={edge.dashed ? undefined : 0}
        opacity={dimmed && !active ? 0.28 : done ? 0.9 : active ? 1 : 0.85}
      />
      {showPackets && !reduced
        ? [0, 0.55].map((begin) => (
            <circle key={begin} r={begin === 0 ? 3.4 : 2.3} fill={color} opacity={begin === 0 ? 0.95 : 0.55}>
              <animateMotion dur={packetDur} begin={`${begin}s`} repeatCount="indefinite" path={built.d} />
            </circle>
          ))
        : null}
      {label ? (
        <g transform={`translate(${built.labelX} ${built.labelY})`} aria-hidden>
          <rect
            x={-labelWidth / 2}
            y={-10}
            width={labelWidth}
            height={20}
            rx={10}
            fill="var(--ag-node)"
            stroke="var(--ag-node-border)"
          />
          <text
            textAnchor="middle"
            y="4"
            fill="var(--ag-ink)"
            fontSize="12"
            fontWeight={600}
            fontFamily="inherit"
          >
            {label}
          </text>
        </g>
      ) : null}
    </g>
  );
}
