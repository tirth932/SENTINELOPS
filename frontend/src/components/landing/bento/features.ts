import type { FeatureId } from "@/lib/copy/landing";

export const featureLayout: { id: FeatureId; span: string; spot: string }[] = [
  { id: "tools", span: "md:col-span-2 xl:col-span-8", spot: "var(--accent)" },
  { id: "approval", span: "xl:col-span-4 xl:row-span-2", spot: "var(--approval)" },
  { id: "recovery", span: "xl:col-span-4", spot: "var(--critical)" },
  { id: "injection", span: "xl:col-span-4", spot: "var(--success)" },
  { id: "memory", span: "xl:col-span-4", spot: "var(--info)" },
  { id: "reports", span: "xl:col-span-4", spot: "var(--warning)" },
  { id: "mcp", span: "xl:col-span-4", spot: "var(--accent-2)" },
];
