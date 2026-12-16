"use client";

import { Background, Controls, Handle, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

function ServiceNode({ data }: NodeProps) {
  const name = String(data.name ?? "");
  const status = String(data.status ?? "unknown");
  const affected = Boolean(data.affected);
  const tone = status === "healthy" ? "bg-success" : status.includes("degrad") ? "bg-warning" : status === "unknown" ? "bg-muted" : "bg-critical";
  return (
    <div className={`w-[180px] rounded-2xl border bg-card px-3 py-2 text-text shadow-[inset_0_1px_0_var(--highlight)] ${affected ? "border-critical" : "border-border"}`}>
      <Handle type="target" position={Position.Left} />
      <span className={`mb-1 inline-block h-1.5 w-1.5 rounded-full ${tone}`} />
      <p className="text-sm font-medium">{name}</p>
      <p className="font-mono text-[11px] text-muted">{status}</p>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = { service: ServiceNode };

export function ServiceFlow({
  nodes,
  edges,
  onSelect,
}: {
  nodes: Node[];
  edges: Edge[];
  onSelect: (id: string) => void;
}) {
  return (
    <div className="service-flow h-[420px] overflow-hidden rounded-3xl border border-border bg-bg-secondary/70 lg:h-[560px]">
      <ReactFlow nodes={nodes} edges={edges} fitView nodeTypes={nodeTypes} nodesDraggable={false} onNodeClick={(_event, node) => onSelect(node.id)}>
        <Background color="var(--grid)" />
        <Controls />
      </ReactFlow>
    </div>
  );
}
