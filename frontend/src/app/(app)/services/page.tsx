"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { PageIntro } from "@/components/app/page-intro";
import { Button, Card, ErrorState, Input, Label, Skeleton, StatusPill } from "@/components/ui";
import { lookupScenario } from "@/lib/copy";
import { api } from "@/lib/api";
import type { HealthMap, ServiceMap } from "@/lib/types";
import type { Edge, Node } from "@xyflow/react";

const ServiceFlow = dynamic(() => import("@/components/app/service-flow").then((mod) => mod.ServiceFlow), {
  ssr: false,
  loading: () => <Skeleton className="h-[420px] w-full lg:h-[560px]" />,
});

const columns: Record<string, { x: number; y: number }> = {
  "api-gateway": { x: 280, y: 0 },
  "auth-service": { x: 40, y: 160 },
  "payment-service": { x: 280, y: 160 },
  "customer-service": { x: 520, y: 160 },
  "postgres-db": { x: 40, y: 340 },
  redis: { x: 280, y: 340 },
  "payment-provider": { x: 520, y: 340 },
};

export default function ServicesPage() {
  const [selected, setSelected] = useState<string | null>(null);
  const map = useQuery({ queryKey: ["services"], queryFn: () => api<ServiceMap>("/services") });
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<HealthMap>("/services/health") });
  const healthByService = useMemo(() => {
    const table = new Map<string, HealthMap["services"][number]>();
    health.data?.services.forEach((item) => table.set(item.service, item));
    return table;
  }, [health.data]);

  if (map.isLoading || health.isLoading) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-[420px]" />
      </div>
    );
  }
  if (map.isError || health.isError || !map.data || !health.data) {
    return <ErrorState message="Service map failed to load" onRetry={() => void map.refetch()} />;
  }

  const nodes: Node[] = map.data.services.map((service) => {
    const status = healthByService.get(service.key)?.status ?? "unknown";
    const affected = health.data.focus === service.key || health.data.blast_radius.includes(service.key);
    return {
      id: service.key,
      type: "service",
      position: columns[service.key] ?? { x: 0, y: 0 },
      data: { name: service.name, status, affected },
    };
  });
  const edges: Edge[] = map.data.dependencies.map((edge) => ({
    id: `${edge.upstream}-${edge.downstream}`,
    source: edge.upstream,
    target: edge.downstream,
    animated: health.data.blast_radius.includes(edge.downstream) || health.data.focus === edge.upstream,
  }));
  const detail = selected ? healthByService.get(selected) : undefined;
  const meta = map.data.services.find((service) => service.key === selected);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">Services and Connections</h1>
        <PageIntro id="services" />
        <p className="mt-2 text-sm text-muted">
          Simulated health for {lookupScenario(health.data.scenario_key)?.title || "the current sandbox"}.
          {health.data.recovered ? " The latest approved action recovered this world." : ""}
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <ServiceFlow nodes={nodes} edges={edges} onSelect={setSelected} />
        <Card>
          <h2 className="font-medium">{meta?.name ?? selected ?? "Select a service"}</h2>
          <p className="mt-1 font-mono text-xs text-muted">{selected ?? "Click a node"}</p>
          {detail ? (
            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex items-center justify-between">
                <dt className="text-muted">Status</dt>
                <StatusPill tone={detail.status === "healthy" ? "healthy" : "critical"}>{detail.status}</StatusPill>
              </div>
              <div>Error rate <span className="font-mono">{detail.error_rate}</span></div>
              <div>p95 <span className="font-mono">{detail.latency_ms_p95} ms</span></div>
              <p className="text-muted">{detail.message}</p>
              {health.data.blast_radius.length > 0 ? (
                <p className="text-xs text-muted">Blast radius · {health.data.blast_radius.join(", ")}</p>
              ) : null}
            </dl>
          ) : (
            <p className="mt-3 text-sm text-muted">Click a node. Health numbers are simulated and only apply to sandbox incidents.</p>
          )}
        </Card>
      </div>
      <Connectors />
      <CreateService />
    </div>
  );
}

function Connectors() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["connectors"],
    queryFn: () => api<{ items: { kind: string; status: string; connected: boolean; scope: string; detail: string }[] }>("/connectors"),
  });
  const test = useMutation({
    mutationFn: (kind: string) => api(`/connectors/${kind}/test`, { method: "POST" }),
    onSuccess: () => {
      toast.message("Connector is not configured");
      void client.invalidateQueries({ queryKey: ["connectors"] });
    },
  });
  return (
    <Card>
      <h2 className="font-medium">Connections</h2>
      <p className="mt-1 text-sm text-muted">A connector stays not configured until a real test succeeds. None are live.</p>
      <ul className="mt-3 space-y-2 text-sm">
        {query.data?.items.map((item) => (
          <li key={item.kind} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border px-3 py-2">
            <span>
              {item.kind} · {item.status} · {item.scope}
            </span>
            <Button variant="quiet" size="sm" onClick={() => test.mutate(item.kind)}>
              Test connection
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function CreateService() {
  const client = useQueryClient();
  const create = useMutation({
    mutationFn: (body: { key: string; name: string }) => api("/services", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => {
      toast.success("Service added");
      void client.invalidateQueries({ queryKey: ["services"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  return (
    <Card>
      <h2 className="font-medium">Add a service</h2>
      <form
        className="mt-3 grid gap-3 md:grid-cols-[1fr_1fr_auto]"
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          create.mutate({ key: String(form.get("key") || ""), name: String(form.get("name") || "") });
          event.currentTarget.reset();
        }}
      >
        <div>
          <Label htmlFor="service-key">Key</Label>
          <Input id="service-key" name="key" placeholder="billing-api" required />
        </div>
        <div>
          <Label htmlFor="service-name">Name</Label>
          <Input id="service-name" name="name" placeholder="Billing API" required />
        </div>
        <Button className="self-end" type="submit">
          Save
        </Button>
      </form>
    </Card>
  );
}
