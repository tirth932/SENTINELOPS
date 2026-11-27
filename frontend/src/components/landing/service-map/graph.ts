import type { ServiceId } from "@/lib/copy/landing";

export type Box = { id: ServiceId; x: number; y: number; w: number; h: number };

export const VIEW = { w: 1200, h: 760 };

/** Preview tree only. Auth and Customer are leaves, matching the landing diagram. */
export const boxes: Box[] = [
  { id: "api-gateway", x: 470, y: 16, w: 260, h: 168 },
  { id: "auth-service", x: 16, y: 292, w: 260, h: 168 },
  { id: "payment-service", x: 470, y: 292, w: 260, h: 168 },
  { id: "customer-service", x: 924, y: 292, w: 260, h: 168 },
  { id: "postgres-db", x: 140, y: 568, w: 260, h: 168 },
  { id: "redis", x: 470, y: 568, w: 260, h: 168 },
  { id: "payment-provider", x: 800, y: 568, w: 260, h: 168 },
];

/** Caller depends on callee. */
export const edges: { from: ServiceId; to: ServiceId }[] = [
  { from: "api-gateway", to: "auth-service" },
  { from: "api-gateway", to: "payment-service" },
  { from: "api-gateway", to: "customer-service" },
  { from: "payment-service", to: "postgres-db" },
  { from: "payment-service", to: "redis" },
  { from: "payment-service", to: "payment-provider" },
];

export const nav: Record<ServiceId, { up?: ServiceId; down?: ServiceId; left?: ServiceId; right?: ServiceId }> = {
  "api-gateway": { down: "payment-service" },
  "auth-service": { up: "api-gateway", right: "payment-service" },
  "payment-service": { up: "api-gateway", left: "auth-service", right: "customer-service", down: "redis" },
  "customer-service": { up: "api-gateway", left: "payment-service" },
  "postgres-db": { up: "payment-service", right: "redis" },
  redis: { up: "payment-service", left: "postgres-db", right: "payment-provider" },
  "payment-provider": { up: "payment-service", left: "redis" },
};

export const mobileOrder: { id: ServiceId; depth: number }[] = [
  { id: "api-gateway", depth: 0 },
  { id: "auth-service", depth: 1 },
  { id: "payment-service", depth: 1 },
  { id: "postgres-db", depth: 2 },
  { id: "redis", depth: 2 },
  { id: "payment-provider", depth: 2 },
  { id: "customer-service", depth: 1 },
];

export function edgePath(from: Box, to: Box) {
  const x1 = from.x + from.w / 2;
  const y1 = from.y + from.h;
  const x2 = to.x + to.w / 2;
  const y2 = to.y;
  const mid = (y1 + y2) / 2;
  return `M ${x1} ${y1} C ${x1} ${mid}, ${x2} ${mid}, ${x2} ${y2}`;
}

const children = new Map<ServiceId, ServiceId[]>();
const parents = new Map<ServiceId, ServiceId[]>();
for (const edge of edges) {
  children.set(edge.from, [...(children.get(edge.from) ?? []), edge.to]);
  parents.set(edge.to, [...(parents.get(edge.to) ?? []), edge.from]);
}

function walk(start: ServiceId, next: Map<ServiceId, ServiceId[]>, maxDepth: number) {
  const dist = new Map<ServiceId, number>();
  const queue: ServiceId[] = [start];
  const seen = new Set<ServiceId>([start]);
  while (queue.length > 0) {
    const current = queue.shift() as ServiceId;
    const depth = current === start ? 0 : (dist.get(current) ?? 0);
    if (depth >= maxDepth) continue;
    for (const item of next.get(current) ?? []) {
      if (seen.has(item)) continue;
      seen.add(item);
      dist.set(item, depth + 1);
      queue.push(item);
    }
  }
  return dist;
}

/** Ancestors plus descendants, depth-capped at six. Siblings are not pulled in. */
export function blast(focus: ServiceId, maxDepth = 6) {
  const down = walk(focus, children, maxDepth);
  const up = walk(focus, parents, maxDepth);
  const radius = new Set<ServiceId>([...down.keys(), ...up.keys()]);
  const depth = Math.max(0, ...down.values(), ...up.values());
  return { down, up, radius, depth };
}

export function boxById(id: ServiceId) {
  return boxes.find((box) => box.id === id) as Box;
}
