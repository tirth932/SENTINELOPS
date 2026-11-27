import type { Box, Route, Side } from "@/components/landing/agent-graph/config";

export type Point = { x: number; y: number };

export type BuiltEdge = {
  d: string;
  labelX: number;
  labelY: number;
};

function round(value: number): number {
  return Math.round(value * 10) / 10;
}

export function anchor(box: Box, side: Side, t = 0.5): Point {
  const along = Math.min(0.92, Math.max(0.08, t));
  if (side === "left") return { x: box.x, y: box.y + box.h * along };
  if (side === "right") return { x: box.x + box.w, y: box.y + box.h * along };
  if (side === "top") return { x: box.x + box.w * along, y: box.y };
  return { x: box.x + box.w * along, y: box.y + box.h };
}

function nudge(point: Point, side: Side, distance: number): Point {
  if (side === "left") return { x: point.x - distance, y: point.y };
  if (side === "right") return { x: point.x + distance, y: point.y };
  if (side === "top") return { x: point.x, y: point.y - distance };
  return { x: point.x, y: point.y + distance };
}

function cubicPoint(p0: Point, p1: Point, p2: Point, p3: Point, t: number): Point {
  const u = 1 - t;
  return {
    x: u ** 3 * p0.x + 3 * u ** 2 * t * p1.x + 3 * u * t ** 2 * p2.x + t ** 3 * p3.x,
    y: u ** 3 * p0.y + 3 * u ** 2 * t * p1.y + 3 * u * t ** 2 * p2.y + t ** 3 * p3.y,
  };
}

function path(parts: number[]): string {
  const [x0, y0, x1, y1, x2, y2, x3, y3, x4, y4, x5, y5, x6, y6] = parts.map(round);
  if (parts.length === 8) {
    return `M ${x0} ${y0} C ${x1} ${y1}, ${x2} ${y2}, ${x3} ${y3}`;
  }
  return `M ${x0} ${y0} C ${x1} ${y1}, ${x2} ${y2}, ${x3} ${y3} C ${x4} ${y4}, ${x5} ${y5}, ${x6} ${y6}`;
}

/** Cubic bezier between node borders, or a smooth bus when the route names one. */
export function buildEdge(from: Box, to: Box, route: Route): BuiltEdge {
  const start = anchor(from, route.fromSide, route.fromT ?? 0.5);
  const end = anchor(to, route.toSide, route.toT ?? 0.5);

  if (route.busY != null) {
    const y = route.busY;
    const mid = (start.x + end.x) / 2;
    return {
      d: path([start.x, start.y, start.x, y, start.x, y, mid, y, end.x, y, end.x, y, end.x, end.y]),
      labelX: route.labelX ?? mid + (route.labelDx ?? 0),
      labelY: route.labelY ?? y + (route.labelDy ?? -16),
    };
  }

  if (route.busX != null) {
    const x = route.busX;
    const mid = (start.y + end.y) / 2;
    return {
      d: path([start.x, start.y, x, start.y, x, start.y, x, mid, x, end.y, x, end.y, end.x, end.y]),
      labelX: route.labelX ?? x + (route.labelDx ?? 0),
      labelY: route.labelY ?? mid + (route.labelDy ?? 0),
    };
  }

  const distance = Math.hypot(end.x - start.x, end.y - start.y) || 1;
  const curvature = route.curvature ?? 0.46;
  const handle = Math.max(14, Math.min(120, distance * curvature));
  const c1 = nudge(start, route.fromSide, handle);
  const c2 = nudge(end, route.toSide, handle);
  const label = cubicPoint(start, c1, c2, end, 0.5);
  return {
    d: path([start.x, start.y, c1.x, c1.y, c2.x, c2.y, end.x, end.y]),
    labelX: route.labelX ?? label.x + (route.labelDx ?? 0),
    labelY: route.labelY ?? label.y + (route.labelDy ?? -12),
  };
}
