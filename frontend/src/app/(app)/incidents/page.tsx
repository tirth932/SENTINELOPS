"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { toast } from "sonner";
import { PageIntro } from "@/components/app/page-intro";
import { Badge, Button, EmptyState, ErrorState, Input, Label, Modal, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { lookupScenario, lookupStatus } from "@/lib/copy";
import type { IncidentBrief, Scenario } from "@/lib/types";
import { cn, severityClass } from "@/lib/utils";

const severities = ["", "critical", "high", "medium", "low"];
const statuses = ["", "new", "investigating", "awaiting_approval", "resolved", "failed", "escalated"];

export default function IncidentsPage() {
  return (
    <Suspense fallback={null}>
      <IncidentsBody />
    </Suspense>
  );
}

function IncidentsBody() {
  const search = useSearchParams();
  const [severity, setSeverity] = useState(search.get("severity") ?? "");
  const [status, setStatus] = useState(search.get("status") ?? "");
  const [q, setQ] = useState(search.get("q") ?? "");
  const [open, setOpen] = useState(false);
  const [sort, setSort] = useState<{ key: "public_id" | "title" | "service" | "severity" | "status"; dir: "asc" | "desc" }>({
    key: "public_id",
    dir: "desc",
  });
  const params = new URLSearchParams();
  if (severity) params.set("severity", severity);
  if (status) params.set("status", status);
  if (q) params.set("q", q);
  const query = useQuery({
    queryKey: ["incidents", severity, status, q],
    queryFn: () => api<{ items: IncidentBrief[]; total: number }>(`/incidents?${params.toString()}`),
  });
  const scenarios = useQuery({
    queryKey: ["scenarios"],
    queryFn: () => api<{ items: Scenario[] }>("/scenarios"),
    enabled: open,
  });
  const items = useMemo(() => {
    const rows = [...(query.data?.items ?? [])];
    rows.sort((a, b) => {
      const left = String(a[sort.key] ?? "");
      const right = String(b[sort.key] ?? "");
      return sort.dir === "asc" ? left.localeCompare(right) : right.localeCompare(left);
    });
    return rows;
  }, [query.data?.items, sort]);

  function toggleSort(key: typeof sort.key) {
    setSort((current) => ({ key, dir: current.key === key && current.dir === "asc" ? "desc" : "asc" }));
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold tracking-[-0.03em]">Investigations</h1>
          <PageIntro id="incidents" />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="quiet" onClick={() => setOpen(true)}>
            Open a sandbox example
          </Button>
          <Button asChild>
            <Link href="/investigations/new">New investigation</Link>
          </Button>
        </div>
      </div>
      <div>
        <Label htmlFor="q">Search</Label>
        <Input id="q" value={q} onChange={(event) => setQ(event.target.value)} placeholder="Title or INC id" />
      </div>
      <div className="flex flex-wrap gap-2" aria-label="Severity">
        {severities.map((item) => (
          <FilterChip key={item || "any-severity"} active={severity === item} onClick={() => setSeverity(item)}>
            {item || "Any severity"}
          </FilterChip>
        ))}
      </div>
      <div className="flex flex-wrap gap-2" aria-label="Status">
        {statuses.map((item) => (
          <FilterChip key={item || "any-status"} active={status === item} onClick={() => setStatus(item)}>
            {item ? lookupStatus(item).label : "Any status"}
          </FilterChip>
        ))}
      </div>
      {query.isLoading ? <div role="status" aria-label="Loading investigations"><Skeleton className="h-40" /></div> : null}
      {query.isError ? <ErrorState message="Could not load incidents" onRetry={() => void query.refetch()} /> : null}
      <div className="overflow-x-auto rounded-2xl border border-border bg-card/70">
        <table aria-label="Investigation list" className="w-full min-w-[640px] text-left text-sm">
          <thead className="text-xs uppercase tracking-wide text-muted">
            <tr>
              <SortHeader label="ID" onClick={() => toggleSort("public_id")} />
              <SortHeader label="Title" onClick={() => toggleSort("title")} />
              <SortHeader label="Service" onClick={() => toggleSort("service")} />
              <SortHeader label="Severity" onClick={() => toggleSort("severity")} />
              <SortHeader label="Status" onClick={() => toggleSort("status")} />
            </tr>
          </thead>
          <tbody>
            {query.data && items.length === 0 ? (
              <tr>
                <td colSpan={5} className="border-t border-border p-0">
                  <EmptyState
                    className="rounded-none border-0 bg-transparent shadow-none"
                    title="No incidents match"
                    body="No incidents match these filters."
                  />
                </td>
              </tr>
            ) : null}
            {items.map((item) => (
              <tr key={item.id} className="border-t border-border">
                <td className="px-3 py-3 font-mono text-xs">{item.public_id}</td>
                <td className="px-3 py-3">
                  <Link href={`/incidents/${item.id}`} className="hover:underline">
                    {item.title}
                  </Link>
                </td>
                <td className="px-3 py-3">{item.service}</td>
                <td className="px-3 py-3">
                  <Badge className={severityClass(item.severity)}>{item.severity}</Badge>
                </td>
                <td className="px-3 py-3">
                  <div className="flex flex-col items-start gap-1">
                    <span>
                      {lookupStatus(item.status).label}
                      {item.mode === "sandbox" || item.data_origin === "simulated" ? <Badge className="ml-2">Simulated</Badge> : null}
                    </span>
                    {["completed", "resolved", "failed", "escalated"].includes(item.status) ? (
                      <Link href={`/incidents/${item.id}`} className="text-xs font-medium text-accent">
                        Ask a follow-up
                      </Link>
                    ) : null}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <CreateIncident open={open} onOpenChange={setOpen} scenarios={scenarios.data?.items ?? []} />
    </div>
  );
}

function FilterChip({ active, children, onClick }: { active: boolean; children: React.ReactNode; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "rounded-full border px-3 py-1 text-xs",
        active ? "border-accent bg-accent/10 text-text" : "border-border text-muted hover:text-text",
      )}
    >
      {children}
    </button>
  );
}

function SortHeader({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <th className="px-3 py-2">
      <button type="button" className="uppercase" onClick={onClick}>
        {label}
      </button>
    </th>
  );
}

function CreateIncident({
  open,
  onOpenChange,
  scenarios,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  scenarios: Scenario[];
}) {
  const client = useQueryClient();
  const [scenarioKey, setScenarioKey] = useState("");
  const selected = useMemo(() => scenarios.find((item) => item.key === scenarioKey), [scenarios, scenarioKey]);
  const mutation = useMutation({
    mutationFn: (body: { scenario_key: string }) => api<{ id: string }>("/sandbox/incidents", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => {
      toast.success("Incident opened");
      void client.invalidateQueries({ queryKey: ["incidents"] });
      onOpenChange(false);
    },
    onError: (error: Error) => toast.error(error.message),
  });

  return (
    <Modal open={open} onOpenChange={onOpenChange} title="Open a sandbox example">
      <p className="mb-3 text-sm text-muted">This uses simulated telemetry. It is not a real investigation.</p>
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (!selected) return;
          mutation.mutate({ scenario_key: selected.key });
        }}
      >
        <div className="grid max-h-80 gap-2 overflow-auto sm:grid-cols-2">
          {scenarios.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setScenarioKey(item.key)}
              className={cn(
                "rounded-2xl border p-3 text-left",
                scenarioKey === item.key ? "border-accent bg-accent/10" : "border-border",
              )}
            >
              <span className="block text-sm font-medium">{lookupScenario(item.key)?.title || item.title}</span>
              <span className="mt-1 block text-xs leading-5 text-muted">{lookupScenario(item.key)?.description || "Simulated telemetry."}</span>
              <span className="mt-2 block text-xs text-muted">What this tests: {lookupScenario(item.key)?.fix || item.title}</span>
            </button>
          ))}
        </div>
        <Button type="submit" disabled={mutation.isPending || !selected}>
          Create sandbox incident
        </Button>
      </form>
    </Modal>
  );
}
