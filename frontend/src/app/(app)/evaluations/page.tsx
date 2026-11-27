"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import { PageIntro } from "@/components/app/page-intro";
import { Badge, Button, Card, EmptyState } from "@/components/ui";
import { api } from "@/lib/api";
import { lookupScenario, lookupStatus } from "@/lib/copy";

type Run = {
  id: string;
  status: string;
  model_provider: string;
  model_name: string;
  passed: number;
  total: number;
  config: { execution?: string };
  results: { scenario_key: string; passed: boolean; metrics: { latency_seconds?: number } }[];
};

export default function EvaluationsPage() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["evals"], queryFn: () => api<{ items: Run[] }>("/evaluations/runs") });
  const scenarios = useQuery({
    queryKey: ["eval-scenarios"],
    queryFn: () => api<{ items: { key: string; title: string }[]; note: string }>("/evaluations/scenarios"),
  });
  const run = useMutation({
    mutationFn: () => api<{ passed: number; total: number }>("/evaluations/runs", { method: "POST" }),
    onSuccess: (result) => {
      toast.success(`${result.passed}/${result.total} scenarios passed`);
      void client.invalidateQueries({ queryKey: ["evals"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  const latest = query.data?.items[0];
  const chart = (query.data?.items ?? []).slice().reverse().map((item, index) => ({ name: `#${index + 1}`, passed: item.passed }));
  const ratio = latest && latest.total ? latest.passed / latest.total : 0;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold tracking-[-0.03em]">Evaluation lab</h1>
          <PageIntro id="evaluations" />
          <p className="mt-2 max-w-3xl text-sm text-muted">
            Same 12 scenarios. Automatic approvals happen only here. {scenarios.data?.note}
          </p>
        </div>
        <Button onClick={() => run.mutate()} disabled={run.isPending}>
          {run.isPending ? "Running evaluation" : "Run evaluation"}
        </Button>
      </div>
      {run.isPending ? (
        <div className="h-1 overflow-hidden rounded-full bg-elevated" role="progressbar" aria-label="Evaluation running">
          <div className="h-full w-1/3 animate-pulse rounded-full bg-[linear-gradient(90deg,var(--accent),var(--accent-2))]" />
        </div>
      ) : null}
      {latest ? (
        <div className="grid gap-4 lg:grid-cols-[180px_1fr]">
          <Card className="grid place-items-center">
            <Ring ratio={ratio} label={`${latest.passed}/${latest.total}`} />
            <p className="mt-2 text-center text-xs text-muted">
              {latest.model_provider}/{latest.model_name}
            </p>
          </Card>
          <Card className="h-72">
            <h2 className="mb-2 text-sm font-medium">Past runs</h2>
            <ResponsiveContainer width="100%" height="85%">
              <BarChart data={chart}>
                <XAxis dataKey="name" stroke="var(--muted)" fontSize={12} />
                <YAxis allowDecimals={false} stroke="var(--muted)" fontSize={12} />
                <Tooltip contentStyle={{ background: "var(--card)", border: "1px solid var(--border)", borderRadius: 12, color: "var(--text)" }} />
                <Bar dataKey="passed" fill="var(--accent)" radius={6} />
              </BarChart>
            </ResponsiveContainer>
          </Card>
        </div>
      ) : (
        <EmptyState title="No evaluation runs yet" body="No evaluation runs yet." />
      )}
      <div className="space-y-3">
        {query.data?.items.map((item) => (
          <Card key={item.id}>
            <div className="mb-3 flex flex-wrap gap-2">
              <Badge>{lookupStatus(item.status).label}</Badge>
              <Badge>
                {item.passed}/{item.total}
              </Badge>
              {item.config.execution ? <Badge>{item.config.execution}</Badge> : null}
            </div>
            <ul className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
              {item.results.map((result) => (
                <li key={result.scenario_key} className={`rounded-xl border border-border px-3 py-2 ${result.passed ? "text-success" : "text-critical"}`}>
                  <span className="block text-sm">{lookupScenario(result.scenario_key)?.title || result.scenario_key}</span>
                  <span className="mt-1 block text-xs">
                    {result.passed ? "Passed. The run matched the designed outcome." : "Failed. The run did not match the designed outcome."}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
    </div>
  );
}

function Ring({ ratio, label }: { ratio: number; label: string }) {
  const radius = 36;
  const circ = 2 * Math.PI * radius;
  return (
    <svg viewBox="0 0 100 100" className="h-28 w-28" aria-label={`Pass rate ${label}`}>
      <circle cx="50" cy="50" r={radius} fill="none" stroke="var(--elevated)" strokeWidth="8" />
      <circle
        cx="50"
        cy="50"
        r={radius}
        fill="none"
        stroke="var(--accent)"
        strokeWidth="8"
        strokeDasharray={`${circ * ratio} ${circ}`}
        strokeLinecap="round"
        transform="rotate(-90 50 50)"
      />
      <text x="50" y="54" textAnchor="middle" fill="var(--text)" fontSize="14" fontFamily="var(--font-mono)">
        {label}
      </text>
    </svg>
  );
}
