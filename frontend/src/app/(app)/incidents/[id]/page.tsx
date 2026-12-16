"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowRight, CircleAlert, Clock, FileText, Files, LayoutDashboard, MessageSquare, ScanSearch, Search, Siren, Wrench } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { FollowUpThread } from "@/components/app/follow-up-thread";
import { InvestigationFlow } from "@/components/app/investigation-flow";
import { Term } from "@/components/term";
import { Badge, Button, Card, EmptyState, ErrorState, Label, Modal, Skeleton, StatusPill, TabContent, TabList, TabRoot, TabTrigger, TextArea } from "@/components/ui";
import { ApiError, api, uploadAttachment } from "@/lib/api";
import { continuationDelay, continuationRetryMs, createContinuationGate, shouldContinue } from "@/lib/continuation";
import { publishAlerts, readSeen, rememberSeen } from "@/lib/alerts";
import { causeCopy, explainFinding, humanize, insufficientSentence, lookupEvent, lookupStatus, lookupTool, relativeTime, riskLabel, tabIntros, tidyRecord } from "@/lib/copy";
import { alertsForEvents, deriveFlowState } from "@/lib/copy/flow";
import type { IncidentDetail, Recommendation } from "@/lib/types";
import { attachmentStatusLabel, chainLabel, evidenceDeltaText, fileCountText, findingStatusLabel, fingerprintText, hideBusyRefreshError, processingText, runOutcomeLabel, selectionText, statusTextRepeatsPill, supportLabel } from "@/lib/investigation";
import { severityClass } from "@/lib/utils";

function waitMessage(error: Error): string {
  if (error instanceof ApiError && error.retryAfter) {
    return `${error.message} Try again in ${error.retryAfter} seconds.`;
  }
  return error.message;
}

function transientApiFailure(error: Error): boolean {
  return error instanceof ApiError && (error.status === 0 || error.status === 503);
}

export default function IncidentPage() {
  const params = useParams<{ id: string }>();
  const client = useQueryClient();
  const [comment, setComment] = useState("");
  const [live, setLive] = useState<string[]>([]);
  const [tabChoice, setTab] = useState<string | null>(null);
  const [highlight, setHighlight] = useState<string | null>(null);
  const [evidenceQuery, setEvidenceQuery] = useState("");
  const [evidenceSource, setEvidenceSource] = useState("");
  const [confirm, setConfirm] = useState<"approve" | "reject" | "request_changes" | null>(null);
  const [stream, setStream] = useState<"connecting" | "live" | "reconnecting" | "paused" | "finished">("connecting");
  const primed = useRef(false);
  const continuation = useRef(createContinuationGate());
  const fileInput = useRef<HTMLInputElement>(null);
  const [continuationAttempt, setContinuationAttempt] = useState(0);
  const [keepFollowUp, setKeepFollowUp] = useState(false);
  const query = useQuery({
    queryKey: ["incident", params.id],
    queryFn: () => api<IncidentDetail>(`/incidents/${params.id}`),
    refetchInterval: (current) => {
      if (continuation.current.inflight) return false;
      const status = current.state.data?.run?.status;
      const attachments = current.state.data?.attachments ?? [];
      const extracting = attachments.some((item) => item.status === "uploaded" || item.status === "processing");
      return extracting || status === "queued" || status === "running" || status === "awaiting_approval" || status === "awaiting_input" ? 2000 : false;
    },
  });

  const followPending = query.data?.follow_up?.status === "pending";
  if (followPending && !keepFollowUp) setKeepFollowUp(true);

  useEffect(() => {
    const detail = query.data;
    if (!detail || !params.id || !shouldContinue(Boolean(detail.needs_continuation), continuation.current, Date.now())) {
      return;
    }
    continuation.current.inflight = true;
    let cancelled = false;
    const retryTimer = { id: undefined as ReturnType<typeof setTimeout> | undefined };
    void api(`/incidents/${params.id}/continuation`, { method: "POST" })
      .then(async () => {
        if (!cancelled) await query.refetch();
      })
      .catch((error: unknown) => {
        const status = error instanceof ApiError ? error.status : 0;
        const retryAfter = error instanceof ApiError ? error.retryAfter : null;
        continuation.current.waitUntil = continuationDelay(status, retryAfter, Date.now());
        const retryMs = continuationRetryMs(status, retryAfter);
        if (retryMs !== null) {
          retryTimer.id = setTimeout(() => {
            if (!cancelled) setContinuationAttempt((attempt) => attempt + 1);
          }, retryMs);
        } else {
          toast.error(error instanceof Error ? error.message : "The investigation could not continue.");
        }
      })
      .finally(() => {
        continuation.current.inflight = false;
      });
    return () => {
      cancelled = true;
      if (retryTimer.id !== undefined) clearTimeout(retryTimer.id);
    };
  }, [params.id, query.data, query.refetch, continuationAttempt]);

  useEffect(() => {
    if (!params.id) return;
    const source = new EventSource(`/api/v1/incidents/${params.id}/events`, { withCredentials: true });
    let dropTimer: ReturnType<typeof setTimeout> | undefined;
    source.onopen = () => {
      if (dropTimer) clearTimeout(dropTimer);
      setStream("live");
    };
    source.onerror = () => {
      if (dropTimer) clearTimeout(dropTimer);
      dropTimer = setTimeout(() => {
        if (source.readyState !== EventSource.OPEN) setStream("reconnecting");
      }, 2000);
    };
    source.onmessage = (event) => {
      const parsed = JSON.parse(event.data) as { message?: string; kind?: string };
      const copy = lookupEvent(parsed.kind);
      setLive((items) => [`${copy.title}. ${copy.sentence}`, ...items].slice(0, 40));
      void client.invalidateQueries({ queryKey: ["incident", params.id] });
    };
    return () => {
      if (dropTimer) clearTimeout(dropTimer);
      source.close();
    };
  }, [params.id, client]);

  function reportActionError(error: Error) {
    if (transientApiFailure(error)) {
      void query.refetch();
      return;
    }
    toast.error(waitMessage(error));
  }

  const investigate = useMutation({
    mutationFn: () => api<{ continuation?: boolean }>(`/incidents/${params.id}/investigations`, { method: "POST" }),
    onSuccess: (body) => {
      toast.success(
        body.continuation
          ? "No job worker is connected. This page will run the investigation."
          : "Investigation queued",
      );
      void query.refetch();
    },
    onError: (error: Error) => reportActionError(error),
  });
  const answer = useMutation({
    mutationFn: (text: string) => api(`/incidents/${params.id}/follow-ups`, { method: "POST", body: JSON.stringify({ answer: text }) }),
    onSuccess: () => {
      toast.success("Answer sent");
      void query.refetch();
    },
    onError: (error: Error) => reportActionError(error),
  });
  const ask = useMutation({
    mutationFn: (text: string) => api<{ answer: string }>(`/incidents/${params.id}/questions`, { method: "POST", body: JSON.stringify({ question: text }) }),
    onSuccess: () => {
      toast.success("Reply added");
      void query.refetch();
    },
    onError: (error: Error) => reportActionError(error),
  });
  const attach = useMutation({
    mutationFn: (file: File) => uploadAttachment(params.id, file),
    onSuccess: () => {
      toast.success("File uploaded");
      void query.refetch();
    },
    onError: (error: Error) => reportActionError(error),
  });
  const decide = useMutation({
    mutationFn: (decision: "approve" | "reject" | "request_changes") =>
      api(`/incidents/${params.id}/approvals/${query.data?.approval?.id}`, {
        method: "POST",
        body: JSON.stringify({ decision, comment }),
      }),
    onSuccess: () => {
      toast.success("Decision recorded");
      setConfirm(null);
      void query.refetch();
    },
    onError: (error: Error) => reportActionError(error),
  });

  useEffect(() => {
    const detail = query.data;
    if (!detail) return;
    const result = alertsForEvents(detail.events, readSeen(), detail.incident.id);
    if (!primed.current) {
      primed.current = true;
      rememberSeen(result.seen);
      publishAlerts(result.alerts.filter((item) => item.tone === "attention"));
      return;
    }
    rememberSeen(result.seen);
    publishAlerts(result.alerts);
    result.alerts.forEach((item) => {
      const options = { description: item.body };
      if (item.tone === "error") toast.error(item.title, options);
      else if (item.tone === "attention") {
        toast.message(item.title, options);
        notifyApproval(item.title, item.body);
      } else toast.message(item.title, options);
    });
  }, [query.data]);

  useEffect(() => {
    window.dispatchEvent(new CustomEvent("sentinelops-stream", { detail: stream }));
  }, [stream]);

  useEffect(() => {
    if (query.data?.approval?.status !== "pending") return;
    const previous = document.title;
    document.title = "(1) Approval needed · SentinelOps";
    return () => {
      document.title = previous;
    };
  }, [query.data?.approval?.status]);

  if (!query.data) {
    if (query.isError) return <ErrorState message="Incident failed to load" onRetry={() => void query.refetch()} />;
    return (
      <div className="space-y-3">
        <Skeleton className="h-20" />
        <Skeleton className="h-48" />
      </div>
    );
  }
  const data = query.data;
  const pending = data.approval?.status === "pending";
  const plan = (data.approval?.payload ?? {}) as Record<string, unknown>;
  const simulated = data.incident.mode === "sandbox" || data.incident.data_origin === "simulated";
  const running = data.run?.status === "running" || data.run?.status === "queued";
  const answering = data.follow_up?.status === "pending";
  const awaitingReply = (data.run?.status === "awaiting_input" || data.incident.status === "awaiting_input") && !answering;
  const flow = deriveFlowState(data.events, data.run?.status ?? null);
  const status = lookupStatus(data.run?.status || data.incident.status);
  const finished = ["completed", "resolved", "failed", "escalated", "partially_completed", "cancelled"].includes(data.run?.status || data.incident.status);
  const outcome = runOutcomeLabel(data.run?.status ?? data.incident.status, data.report_status);
  const showOutcome = !statusTextRepeatsPill(status.label, outcome);
  const showFlow = running || pending || data.run?.status === "queued";
  const refreshStatus = query.error instanceof ApiError ? query.error.status : undefined;
  const hideRefreshError = query.isError && hideBusyRefreshError(true, refreshStatus, data.run?.status ?? data.incident.status);
  const historical = data.report_status === "historical";
  const tab = tabChoice ?? (followPending || keepFollowUp || finished ? "follow-up" : "overview");
  const liveMode = !data.run ? "idle" : pending ? "paused" : running ? stream : "finished";
  const cause = data.report.root_cause;
  const step = nextStep(data);
  const solution = suggestedSolution(data);
  const causeIdentified = Boolean(cause?.statement) && cause?.status !== "insufficient" && cause?.status !== "plausible" && cause?.statement !== insufficientSentence && data.report.model_mode !== "unconfigured";
  const followCount = data.events.filter((item) => item.kind === "question" || item.kind === "answer" || item.kind === "follow_up").length;
  const finding = explainFinding({
    category: cause?.category,
    statement: cause?.statement,
    status: cause?.status,
    modelMode: data.report.model_mode,
  });
  const hasFinding = Boolean(cause?.statement || cause?.status || data.report.model_mode === "unconfigured");

  return (
    <div className="space-y-4">
      {query.isError && !hideRefreshError ? (
        <ErrorState
          message={query.error instanceof Error ? query.error.message : "This incident could not be refreshed."}
          onRetry={() => void query.refetch()}
        />
      ) : null}
      <TabRoot value={tab} onValueChange={setTab}>
      <div className="z-20 -mx-3 space-y-3 border-b border-border bg-bg/80 px-3 py-3 backdrop-blur-xl md:-mx-6 md:px-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="font-mono text-xs text-muted">{data.incident.public_id}</p>
            <h1 className="text-2xl font-semibold tracking-[-0.03em]">{data.incident.title}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Badge className={severityClass(data.incident.severity)}>{data.incident.severity}</Badge>
              <StatusPill tone={status.tone} live={running || pending}>{status.label}</StatusPill>
              {showOutcome ? <Badge>{outcome}</Badge> : null}
              {causeIdentified ? <Badge>Root cause identified</Badge> : null}
              {historical ? <Badge>Historical report</Badge> : null}
              {simulated ? <Badge>Simulated</Badge> : <Badge>Real evidence</Badge>}
              {pending ? <StatusPill tone="approval" live>Approval needed</StatusPill> : null}
            </div>
          </div>
          <Button onClick={() => investigate.mutate()} disabled={investigate.isPending || running} title={running ? "An investigation is already running." : undefined}>
            {data.run && !running ? "Re-run investigation" : "Investigate"}
          </Button>
        </div>
        {historical ? (
          <Card>
            <p className="text-sm">{data.report.report_note || "This report is from an earlier run. The latest run did not replace it."}</p>
            <p className="mt-1 text-xs text-muted">The status above is the latest run. The finding below is not that run&apos;s result.</p>
          </Card>
        ) : null}
        <Card>
          <div className="space-y-3">
            <SummaryLine icon={CircleAlert} label="What happened" text={data.incident.title} />
            <SummaryLine icon={ScanSearch} label="What we found" text={hasFinding ? `${finding.headline} ${finding.detail}`.trim() : summaryLine(data, flow.now)} />
            <SummaryLine icon={ArrowRight} label="What to do next" text={step.text} />
            {solution ? <SummaryLine icon={Wrench} label="Solution" text={solution} /> : null}
          </div>
          {step.kind === "approve" ? (
            <Button className="mt-3" onClick={() => setTab("remediation")}>Review and approve the fix</Button>
          ) : null}
          {solution && step.kind !== "approve" ? (
            <Button className="mt-3" variant="quiet" onClick={() => setTab("remediation")}>Open the full solution</Button>
          ) : null}
          <p className="mt-3 text-xs text-muted">
            <span className="font-mono">{data.incident.public_id}</span>
            {" · "}
            <span suppressHydrationWarning title={data.incident.detected_at}>{relativeTime(data.incident.detected_at)}</span>
            {data.incident.service ? ` · ${data.incident.service}` : ""}
            {simulated ? " · Simulated telemetry" : ""}
          </p>
        </Card>
        {showFlow ? <InvestigationFlow flow={flow} compact live={liveMode} /> : null}
        <TabList>
          {incidentTabs.map((item) => {
            const Icon = item.icon;
            const count = item.id === "evidence" ? data.evidence.length : item.id === "follow-up" ? followCount : item.id === "remediation" && pending ? 1 : 0;
            return (
              <TabTrigger key={item.id} value={item.id}>
                <span className="inline-flex items-center gap-1.5">
                  <Icon size={14} aria-hidden />
                  {item.label}
                  {count > 0 ? <span className="rounded-full bg-elevated px-1.5 text-[10px]">{count}</span> : null}
                </span>
              </TabTrigger>
            );
          })}
        </TabList>
      </div>
        <TabContent value="overview" className="space-y-3 pt-4">
          <p className="text-sm text-muted">{tabIntros.overview}</p>
          <Card>
            <h2 className="text-sm font-medium">What happened</h2>
            <p className="mt-2 text-sm leading-6">{data.incident.description}</p>
            <p className="mt-3 text-xs text-muted">Service {data.incident.service || data.incident.service_key || "not named"}</p>
          </Card>
          <Card>
            <h2 className="text-sm font-medium">What we found</h2>
            {hasFinding ? (
              <>
                <p className="mt-2 text-sm">{finding.headline}</p>
                {finding.detail ? <p className="mt-2 text-sm text-muted">{finding.detail}</p> : null}
                {cause?.statement && cause.statement !== finding.headline ? (
                  <p className="mt-2 text-xs text-muted">Recorded finding: {tidyRecord(cause.statement)}</p>
                ) : null}
              </>
            ) : (
              <p className="mt-2 text-sm leading-6">No cause yet. Start the investigation to look.</p>
            )}
            {data.hypotheses[0] ? (
              <p className="mt-3 text-xs text-muted">
                {data.hypotheses[0].confidence ? `${data.hypotheses[0].confidence} evidence strength. ` : ""}
                Supporting {data.hypotheses[0].supporting.length} · Contradicting {data.hypotheses[0].contradicting.length} · Missing {data.hypotheses[0].missing.length}. This is not a probability.
              </p>
            ) : null}
          </Card>
          <Card>
            <h2 className="text-sm font-medium">Investigation status</h2>
            <p className="mt-2 text-xs text-muted">
              {data.incident.severity} severity · {data.incident.status.replaceAll("_", " ")} · {data.evidence.length} evidence rows ·{" "}
              {data.evidence.filter((item) => item.attributes?.parse_status === "failed").length} failed parses ·{" "}
              {data.tasks.filter((task) => task.status === "completed").length} agents completed ·{" "}
              {data.tasks.filter((task) => task.status === "failed").length} failed ·{" "}
              {data.report.root_cause?.status || "no root-cause status"} · updated {data.incident.detected_at}
              {data.run?.started_at && data.run.finished_at ? ` · ran ${Math.max(0, Math.round((Date.parse(data.run.finished_at) - Date.parse(data.run.started_at)) / 1000))}s` : ""}
            </p>
          </Card>
          <Card>
            <h2 className="text-sm font-medium">What you should do</h2>
            <p className="mt-2 text-sm leading-6">{hasFinding ? outcomeLine(data, flow.next) : status.next}</p>
            {pending ? (
              <Button className="mt-3" onClick={() => setTab("remediation")}>Review the proposed fix</Button>
            ) : null}
          </Card>
        </TabContent>
        <TabContent value="investigation" className="space-y-3 pt-4">
          <p className="text-sm text-muted">{tabIntros.investigation}</p>
          {data.report.previous_conclusion?.category ? (
            <Card>
              <h2 className="text-sm font-medium">What changed</h2>
              <p className="mt-2 text-sm">
                Previous conclusion: {data.report.previous_conclusion.category.replaceAll("_", " ")}. Current conclusion:{" "}
                {(data.report.previous_conclusion.current_category || "not recorded").replaceAll("_", " ")}.
              </p>
              <p className="mt-1 text-xs text-muted">{data.report.previous_conclusion.note}</p>
            </Card>
          ) : null}
          {fingerprintText(data.report.fingerprint) ? (
            <Card>
              <h2 className="text-sm font-medium">Investigation fingerprint</h2>
              <p className="mt-2 text-sm">{fingerprintText(data.report.fingerprint)}</p>
              <p className="mt-1 text-xs text-muted">This identifies the stored evidence and the rules version. The written summary can still change.</p>
            </Card>
          ) : null}
          {selectionText(data.report.selection) ? (
            <Card>
              <h2 className="text-sm font-medium">Evidence selection</h2>
              <p className="mt-2 text-sm">{selectionText(data.report.selection)}</p>
            </Card>
          ) : null}
          {processingText(data.report.processing) ? (
            <Card>
              <h2 className="text-sm font-medium">File coverage</h2>
              <p className="mt-2 text-sm">{processingText(data.report.processing)}</p>
            </Card>
          ) : null}
          {evidenceDeltaText(data.report.evidence_delta) ? (
            <Card>
              <h2 className="text-sm font-medium">Evidence changes</h2>
              <p className="mt-2 text-sm">{evidenceDeltaText(data.report.evidence_delta)}</p>
            </Card>
          ) : null}
          <InvestigationFlow flow={flow} events={data.events} live={liveMode} />
          {data.hypotheses.length === 0 ? <EmptyState title="No hypotheses yet" body="Hypotheses appear after the specialists finish reading the telemetry." /> : null}
          <div className="grid gap-3">
            {data.hypotheses.map((item) => (
              <Card key={item.category + item.description}>
                <div className="mb-2 flex items-center justify-between gap-2">
                  <h2 className="font-medium">
                    {item.rank ? `H${item.rank}. ` : ""}
                    {causeCopy[item.category]?.title || humanize(item.category) || "Possible cause"}
                  </h2>
                  <div className="flex flex-wrap gap-1">
                    {item.confidence ? <Badge>{item.confidence} evidence</Badge> : null}
                    <Badge>{lookupStatus(item.status).label}</Badge>
                  </div>
                </div>
                <p className="text-sm">{tidyRecord(item.description)}</p>
                <p className="mt-2 text-xs text-muted">{item.explanation}</p>
                {item.details?.support_label ? <p className="mt-1 text-xs text-muted">Support: {supportLabel(item.details.support_label)}. Evidence strength is not a probability.</p> : null}
                {item.details?.relation ? <p className="mt-1 text-xs text-muted">Relationship: {item.details.relation.replaceAll("_", " ")}</p> : null}
                {item.details?.role ? <p className="mt-1 text-xs text-muted">Role: {item.details.role.replaceAll("_", " ")}</p> : null}
                {item.details?.security_status ? <p className="mt-1 text-xs text-muted">Security status: {item.details.security_status.replaceAll("_", " ")}</p> : null}
                {item.details?.rank_reason ? <p className="mt-1 text-xs text-muted">{item.details.rank_reason}</p> : null}
                {item.details?.limitation ? <p className="mt-1 text-xs text-muted">{item.details.limitation}</p> : null}
                {item.details?.assumptions?.length ? <p className="mt-1 text-xs text-muted">Assumption: {item.details.assumptions.join(" ")}</p> : null}
                {item.details?.confirm_if?.length ? <p className="mt-1 text-xs text-muted">Would support it: {item.details.confirm_if[0]}</p> : null}
                {item.details?.reject_if?.length ? <p className="mt-1 text-xs text-muted">Would reject it: {item.details.reject_if[0]}</p> : null}
                {item.details?.tests?.length ? (
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-muted">
                    {item.details.tests.map((test) => (
                      <li key={test}>{test}</li>
                    ))}
                  </ul>
                ) : null}
                <div className="mt-3 grid gap-2 text-xs md:grid-cols-3">
                  <EvidenceLane label="supporting" ids={item.supporting} onPick={(id) => { setHighlight(id); setTab("evidence"); }} />
                  <EvidenceLane label="contradicting" ids={item.contradicting} onPick={(id) => { setHighlight(id); setTab("evidence"); }} />
                  <EvidenceLane label="missing" ids={item.missing} onPick={(id) => { setHighlight(id); setTab("evidence"); }} />
                </div>
              </Card>
            ))}
          </div>
          {(data.report.propagation ?? []).length ? (
            <Card>
              <h2 className="text-sm font-medium">Failure chain</h2>
              <p className="mt-1 text-xs text-muted">An edge exists only when both signals are stored and the earlier time has a timezone.</p>
              <ul className="mt-3 space-y-2 text-sm">
                {(data.report.propagation ?? []).map((edge) => (
                  <li key={`${edge.from_id}-${edge.to_id}-${edge.relation}`}>
                    <span className="font-medium">{edge.from_category.replaceAll("_", " ")}</span>
                    {" "}{edge.relation}{" "}
                    <span className="font-medium">{edge.to_category.replaceAll("_", " ")}</span>
                    <p className="text-xs text-muted">{edge.limit}</p>
                    <p className="text-xs text-muted">{chainLabel(edge)}</p>
                    {edge.alternative ? <p className="text-xs text-muted">{edge.alternative}</p> : null}
                    <p className="font-mono text-xs text-muted">{edge.evidence_ids.join(", ")}</p>
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}
          {(data.report.rejected_cycles ?? []).length ? (
            <Card>
              <h2 className="text-sm font-medium">Rejected loops</h2>
              <ul className="mt-2 space-y-2 text-sm">
                {(data.report.rejected_cycles ?? []).map((item) => (
                  <li key={`${item.from_category}-${item.to_category}`}>
                    {item.from_category.replaceAll("_", " ")} to {item.to_category.replaceAll("_", " ")}: {item.reason}
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}
          {(data.report.diagnostics ?? []).length ? (
            <Card>
              <h2 className="text-sm font-medium">Diagnostic plan</h2>
              <p className="mt-1 text-xs text-muted">These checks are read-only. Nothing here was executed.</p>
              <ul className="mt-3 space-y-3 text-sm">
                {(data.report.diagnostics ?? []).map((step) => (
                  <li key={step.name}>
                    <p className="font-medium">{step.name}</p>
                    <p className="text-muted">{step.objective}</p>
                    <p className="text-xs text-muted">Needs: {step.required_evidence}</p>
                    <p className="text-xs text-muted">Expected: {step.expected_observation}</p>
                    {step.inconclusive ? <p className="text-xs text-muted">Inconclusive when: {step.inconclusive}</p> : null}
                    {step.permission ? <p className="text-xs text-muted">{step.permission}</p> : null}
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}
        </TabContent>
        <TabContent value="agents" className="space-y-4 pt-4">
          <p className="text-sm text-muted">{tabIntros.agents}</p>
          <div className="flex gap-3 overflow-x-auto pb-2">
            {data.tasks.length === 0 ? <p className="text-sm text-muted">Agents appear after the run starts.</p> : null}
            {data.tasks.map((task, index) => (
              <Card key={`${task.agent}-${index}`} className="min-w-[200px]">
                <p className="font-mono text-xs text-muted">0{index + 1}</p>
                <h2 className={task.status === "failed" ? "text-critical" : "text-text"}>{humanize(task.agent)}</h2>
                <StatusPill className="mt-2" tone={task.status === "failed" ? "critical" : task.status === "running" ? "info" : "healthy"} live={task.status === "running"}>
                  {task.status}
                </StatusPill>
                <p className="mt-2 text-sm text-muted">{task.summary}</p>
                {task.payload?.duration_ms != null ? <p className="mt-1 text-xs text-muted">{task.payload.duration_ms} ms{task.payload.evidence_considered != null ? ` · ${task.payload.evidence_considered} rows` : ""}</p> : null}
                {task.payload?.error ? <p className="mt-1 text-xs text-critical">{task.payload.error}</p> : null}
              </Card>
            ))}
          </div>
          <Card>
            <h2 className="mb-3 flex items-center gap-2 text-sm font-medium">
              <span className="live-dot h-2 w-2 rounded-full bg-info" /> Live events
            </h2>
            <ul className="space-y-2 text-sm">
              {live.length === 0 ? <li className="text-muted">Waiting for execution events.</li> : null}
              {live.map((item, index) => (
                <motion.li key={`${item}-${index}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }}>
                  {item}
                </motion.li>
              ))}
            </ul>
          </Card>
        </TabContent>
        <TabContent value="evidence" className="space-y-3 pt-4">
          <p className="text-sm text-muted">{tabIntros.evidence}</p>
          <Card>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <Label htmlFor="more-evidence">Add a file</Label>
                <p className="mt-1 text-xs leading-5 text-muted">
                  Logs, text, CSV, JSON, YAML, PDF, Word, or a JPEG, PNG, or WEBP image. 10 MB maximum. The file is added as soon as you choose it.
                </p>
              </div>
              <Button type="button" variant="quiet" className="w-full shrink-0 sm:w-auto" disabled={attach.isPending} onClick={() => fileInput.current?.click()}>
                {attach.isPending ? "Uploading…" : "Choose a file"}
              </Button>
            </div>
            <input
              ref={fileInput}
              id="more-evidence"
              type="file"
              accept=".txt,.md,.log,.csv,.json,.yaml,.yml,.jpg,.jpeg,.png,.webp,.pdf,.docx,text/plain,text/markdown,text/csv,application/json,application/yaml,application/pdf,image/jpeg,image/png,image/webp"
              className="sr-only"
              disabled={attach.isPending}
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file && !attach.isPending) attach.mutate(file);
                event.target.value = "";
              }}
            />
            <p className="mt-3 text-xs text-muted">{fileCountText(data.attachments)}</p>
            {processingText(data.report.processing) ? <p className="mt-1 text-xs text-muted">{processingText(data.report.processing)}</p> : null}
            <ul className="mt-3 space-y-1 text-sm">
              {(data.attachments ?? []).map((item) => (
                <li key={item.id}>
                  {item.filename} · {attachmentStatusLabel(item.status)}
                  {item.error ? ` · ${item.error}` : ""}
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <Label htmlFor="evidence-search">Search evidence</Label>
            <input id="evidence-search" value={evidenceQuery} onChange={(event) => setEvidenceQuery(event.target.value)} className="mt-2 w-full rounded-md border border-border bg-transparent px-2 py-1 text-sm" placeholder="Text, service, host, or trace id" />
            <input value={evidenceSource} onChange={(event) => setEvidenceSource(event.target.value)} className="mt-2 w-full rounded-md border border-border bg-transparent px-2 py-1 text-sm" placeholder="Source type, severity, or parse status" />
          </Card>
          {(data.report.quality ?? []).length ? (
            <Card>
              <h2 className="text-sm font-medium">Evidence limits</h2>
              <ul className="mt-2 space-y-2 text-sm">
                {(data.report.quality ?? []).map((item) => (
                  <li key={`${item.filename}-${item.limitation}`}>
                    <p className="font-medium">{item.filename}</p>
                    <p className="text-xs text-muted">{item.limitation}</p>
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}
          {data.evidence.length === 0 ? <EmptyState title="No evidence captured" body="No evidence captured." /> : null}
          {filteredEvidence(data, evidenceQuery, evidenceSource).length === 0 && data.evidence.length > 0 ? <EmptyState title="No evidence matched" body="No stored row matched that filter." /> : null}
          {filteredEvidence(data, evidenceQuery, evidenceSource).map((item) => (
            <Card key={item.id} className={highlight === item.id ? "border-accent" : ""}>
              <div className="mb-1 flex justify-between gap-2 text-xs text-muted">
                <span className="font-mono">{item.id}</span>
                <span>
                  {item.source_type} · {item.verification_status}
                  {item.simulated ? " · simulated" : ""}
                </span>
              </div>
              <p className="mb-2 text-xs text-muted">
                {[item.attributes?.filename, item.attributes?.parse_status, item.attributes?.selection_reason, item.source_ref, item.timestamp || item.attributes?.event_time]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              {item.attributes?.parse_error ? <p className="mb-2 text-xs text-critical">{item.attributes.parse_error}</p> : null}
              <p className="text-sm">{item.content}</p>
            </Card>
          ))}
        </TabContent>
        <TabContent value="timeline" className="space-y-3 pt-4">
          <p className="text-sm text-muted">{tabIntros.timeline}</p>
          {(data.report.timeline ?? []).length ? (
            <Card>
              <h2 className="text-sm font-medium">Evidence timeline</h2>
              <p className="mt-1 text-xs text-muted">Times come from the evidence. Upload time is not used to fill gaps.</p>
              <ol className="mt-3 space-y-3 border-l border-border pl-4">
                {(data.report.timeline ?? []).map((event) => (
                  <li key={`${event.evidence_id}-${event.timestamp}`}>
                    <time className="font-mono text-[11px] text-muted">{event.timestamp}{event.timezone_known === false ? " · timezone unknown" : ""}</time>
                    <p className="text-sm">{event.summary}</p>
                    <button type="button" className="font-mono text-xs text-accent" onClick={() => { setHighlight(event.evidence_id); setTab("evidence"); }}>
                      {event.evidence_id}
                    </button>
                  </li>
                ))}
              </ol>
            </Card>
          ) : null}
          {(data.report.timeline_reading ?? []).length ? (
            <Card>
              <h2 className="text-sm font-medium">Timeline notes</h2>
              <ul className="mt-2 list-disc space-y-1 pl-4 text-sm text-muted">
                {(data.report.timeline_reading ?? []).map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </Card>
          ) : null}
          <h2 className="text-sm font-medium">Investigation activity</h2>
          <ol className="space-y-3 border-l border-border pl-4">
            {data.events.map((event) => {
              const copy = lookupEvent(event.kind);
              return (
                <motion.li key={event.seq} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }}>
                  <p className="text-sm font-medium">{copy.title}</p>
                  <p className="text-sm text-muted">{copy.sentence}</p>
                  <time className="font-mono text-[11px] text-muted" dateTime={event.created_at} title={event.created_at}>{relativeTime(event.created_at)}</time>
                </motion.li>
              );
            })}
          </ol>
        </TabContent>
        <TabContent value="remediation" className="space-y-3 pt-4">
          <p className="text-sm text-muted">{tabIntros.remediation}</p>
          {!simulated ? (
            <Card>
              <p className="text-sm">A real investigation can suggest a next check. It does not run a change against customer infrastructure.</p>
            </Card>
          ) : null}
          <RecommendationList items={data.report.recommendations ?? data.report.remediation?.recommendations ?? []} />
          {!pending && !(data.report.recommendations?.length || data.report.remediation?.recommendations?.length) ? <EmptyState title="No action waiting" body="No fix is waiting. A fix appears here only after the verifier accepts a cause." /> : null}
          {pending ? (
            <Card className="border-approval/40" aria-live="assertive">
              <p className="text-xs uppercase tracking-[0.16em] text-approval">Approval needed {simulated ? "· Simulated" : ""}</p>
              <h2 className="mt-2 text-lg font-semibold">The system wants to do this. Do you approve?</h2>
              <ApprovalBody plan={plan} />
              <TextArea className="mt-3" value={comment} onChange={(event) => setComment(event.target.value)} placeholder="Add a note. Required if you request changes or reject." />
              <div className="mt-4">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    if (typeof Notification === "undefined") return;
                    void Notification.requestPermission();
                  }}
                >
                  Notify me in the browser
                </Button>
                <p className="mt-1 text-xs text-muted">Only for approval requests. The browser asks after you click.</p>
              </div>
              <div className="mt-3 grid gap-3 md:grid-cols-3">
                <div>
                  <Button onClick={() => setConfirm("approve")}>Approve</Button>
                  <p className="mt-2 text-xs text-muted">Runs the fix in the simulator only.</p>
                </div>
                <div>
                  <Button variant="quiet" onClick={() => setConfirm("request_changes")} disabled={comment.trim().length < 2}>Request changes</Button>
                  <p className="mt-2 text-xs text-muted">Stops this fix and asks for a new plan. A note is required.</p>
                </div>
                <div>
                  <Button variant="danger" onClick={() => setConfirm("reject")} disabled={comment.trim().length < 2}>Reject</Button>
                  <p className="mt-2 text-xs text-muted">Does nothing. The incident stays open. A reason is required.</p>
                </div>
              </div>
            </Card>
          ) : null}
          <Card>
            <h2 className="mb-2 text-sm font-medium">Tool calls</h2>
            <ul className="space-y-2 text-sm">
              {data.tool_calls.map((call, index) => {
                const tool = lookupTool(call.tool);
                return (
                  <li key={`${call.tool}-${index}`}>
                    {tool.name} <span className="font-mono text-xs text-muted">· {call.status}{call.dry_run ? " · dry run" : ""}</span>
                    {call.error ? <span className="block text-xs text-critical">{call.error}</span> : null}
                  </li>
                );
              })}
            </ul>
          </Card>
        </TabContent>
        <TabContent value="report" className="space-y-3 pt-4">
          <p className="text-sm text-muted">{tabIntros.report}</p>
          <ReportView
            data={data}
            onCite={(id) => {
              setHighlight(id);
              setTab("evidence");
            }}
          />
          <Button variant="quiet" size="sm" onClick={() => setTab("follow-up")}>
            Ask a follow-up
          </Button>
        </TabContent>
        <TabContent value="follow-up" className="pt-4">
          <FollowUpThread
            events={data.events}
            report={data.report}
            pending={answering}
            busy={running}
            waiting={running || awaitingReply}
            evidence={data.evidence}
            onOpenEvidence={(id) => {
              if (id) setHighlight(id);
              setTab("evidence");
            }}
            onSend={(text) => (data.follow_up?.status === "pending" ? answer.mutateAsync(text) : ask.mutateAsync(text))}
          />
        </TabContent>
      </TabRoot>
      <Modal open={confirm !== null} onOpenChange={(next) => { if (!next) setConfirm(null); }} title="Confirm decision">
        <p className="text-sm text-muted">
          {confirm === "approve"
            ? "This changes the simulator only. It does not touch a real service."
            : confirm === "reject"
              ? "Reject leaves the incident open and runs nothing."
              : "Request changes skips this fix and asks for another plan."}
        </p>
        <div className="mt-4 flex gap-2">
          <Button
            variant={confirm === "reject" ? "danger" : "primary"}
            disabled={!confirm || decide.isPending}
            onClick={() => confirm && decide.mutate(confirm)}
          >
            Confirm {confirm?.replaceAll("_", " ")}
          </Button>
          <Button variant="quiet" onClick={() => setConfirm(null)}>
            Cancel
          </Button>
        </div>
      </Modal>
    </div>
  );
}

function notifyApproval(title: string, body: string) {
  try {
    if (typeof Notification === "undefined" || Notification.permission !== "granted") return;
    new Notification(title, { body });
  } catch {
    /* a blocked notification should not break the page */
  }
}

const incidentTabs = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "investigation", label: "Investigation", icon: Search },
  { id: "agents", label: "Agents", icon: Siren },
  { id: "evidence", label: "Evidence", icon: Files },
  { id: "timeline", label: "Timeline", icon: Clock },
  { id: "remediation", label: "Remediation", icon: Wrench },
  { id: "report", label: "Report", icon: FileText },
  { id: "follow-up", label: "Follow-up", icon: MessageSquare },
] as const;

function suggestedSolution(data: IncidentDetail): string {
  const items = data.report.recommendations ?? data.report.remediation?.recommendations ?? [];
  const immediate = items.find((item) => item.priority === "immediate") ?? items[0];
  return immediate?.description?.trim() || "";
}

function nextStep(data: IncidentDetail): { text: string; kind: "approve" | "live" | "evidence" | "follow" | "start" } {
  const status = data.run?.status || data.incident.status;
  if (data.approval?.status === "pending") return { text: "Review and approve the fix.", kind: "approve" };
  if (status === "running" || status === "queued") return { text: "Watching live.", kind: "live" };
  if (data.report.recovery?.recovered === true) return { text: "Recovered. Health was read again after the fix. You can still ask a follow-up.", kind: "follow" };
  if (data.report.recovery?.recovered === false) return { text: "Not recovered. The action did not fix the problem. You can still ask a follow-up.", kind: "follow" };
  const cause = data.report.root_cause;
  if (!data.run) return { text: "Start an investigation.", kind: "start" };
  if (cause?.status === "insufficient" || cause?.statement === insufficientSentence || data.report.model_mode === "unconfigured") {
    return { text: "Add evidence or rerun.", kind: "evidence" };
  }
  if (cause?.statement || cause?.category) return { text: "Review the fix or ask a follow-up.", kind: "follow" };
  return { text: "Ask a follow-up or read the report.", kind: "follow" };
}

function SummaryLine({ icon: Icon, label, text }: { icon: typeof Search; label: string; text: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > 140;
  return (
    <div className="flex items-start gap-2">
      <Icon size={16} className="mt-1 shrink-0 text-muted" aria-hidden />
      <div className="min-w-0">
        <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">{label}</p>
        <p className={open ? "text-sm leading-6" : "line-clamp-2 text-sm leading-6"}>{text}</p>
        {long ? (
          <button type="button" className="text-xs text-accent" onClick={() => setOpen((value) => !value)}>
            {open ? "Show less" : "Read more"}
          </button>
        ) : null}
      </div>
    </div>
  );
}

function summaryLine(data: IncidentDetail, now: string): string {
  if (!data.run) return "Investigation hasn't started yet. Click Investigate to begin.";
  return now;
}

function outcomeLine(data: IncidentDetail, next: string): string {
  if (data.report.model_mode === "unconfigured" && !(data.report.claims?.length) && !data.report.sections) {
    return "Nothing ran. Open a sandbox example if you want a full simulated investigation.";
  }
  if (data.report.recovery?.recovered === true) return "Recovered. Health was read again after the fix. You can still ask a follow-up.";
  if (data.report.recovery?.recovered === false) return "Not recovered. The action did not fix the problem. You can still ask a follow-up.";
  return next;
}

function ApprovalBody({ plan }: { plan: Record<string, unknown> }) {
  const action = lookupTool(String(plan.action || plan.tool || ""));
  const risk = riskLabel(typeof plan.risk === "string" ? plan.risk : undefined);
  return (
    <dl className="mt-4 grid gap-4 text-sm">
      <div>
        <dt className="text-xs uppercase tracking-[0.14em] text-muted">What it will do</dt>
        <dd className="mt-1">{action.name}. {action.purpose}</dd>
      </div>
      <div>
        <dt className="text-xs uppercase tracking-[0.14em] text-muted">Why</dt>
        <dd className="mt-1">{text(plan.reason)}</dd>
      </div>
      <div>
        <dt className="text-xs uppercase tracking-[0.14em] text-muted">Risk · <Term id="blastRadius">blast radius</Term></dt>
        <dd className="mt-1">{risk.label}. {risk.help} {text(plan.impact)}</dd>
      </div>
      <div>
        <dt className="text-xs uppercase tracking-[0.14em] text-muted">How to undo</dt>
        <dd className="mt-1">{text(plan.rollback)}</dd>
      </div>
      <div>
        <dt className="text-xs uppercase tracking-[0.14em] text-muted"><Term id="dryRun">Dry run</Term></dt>
        <dd className="mt-1">{text(plan.dry_run ?? plan.dry_run_result)}</dd>
      </div>
      <details>
        <summary className="cursor-pointer text-xs text-muted">Technical details</summary>
        <pre className="mt-2 overflow-x-auto rounded-xl border border-border bg-bg/70 p-3 font-mono text-xs leading-5">
          {JSON.stringify(plan.arguments ?? plan, null, 2)}
        </pre>
      </details>
    </dl>
  );
}

function filteredEvidence(data: IncidentDetail, query: string, source: string) {
  const needle = query.trim().toLowerCase();
  const kind = source.trim().toLowerCase();
  const seen = new Set<string>();
  return data.evidence.filter((item) => {
    const blob = [item.content, item.service, item.attributes?.host, item.attributes?.trace_id, item.attributes?.filename, item.source_ref].join(" ").toLowerCase();
    if (needle && !blob.includes(needle)) return false;
    if (kind && ![item.source_type, item.attributes?.severity, item.attributes?.parse_status, item.attributes?.service].join(" ").toLowerCase().includes(kind)) return false;
    if (seen.has(item.id)) return false;
    seen.add(item.id);
    return true;
  });
}

function EvidenceLane({ label, ids, onPick }: { label: string; ids: string[]; onPick: (id: string) => void }) {
  return (
    <div>
      <p className="uppercase tracking-wide text-muted">{label}</p>
      <div className="mt-1 flex flex-wrap gap-1">
        {ids.length === 0 ? <span className="font-mono text-muted">none</span> : null}
        {ids.map((id) => (
          id.startsWith("ev-") ? (
            <button key={id} type="button" className="rounded-full border border-border px-2 py-0.5 font-mono" onClick={() => onPick(id)}>
              {id}
            </button>
          ) : (
            <span key={id} className="text-muted">{id}</span>
          )
        ))}
      </div>
    </div>
  );
}

function ReportView({ data, onCite }: { data: IncidentDetail; onCite: (id: string) => void }) {
  const report = data.report;
  const cause = report.root_cause;
  const recovery = report.recovery;
  const approval = report.approval;
  const plan = report.remediation;
  const claims = report.claims ?? [];
  const finding = explainFinding({
    category: cause?.category,
    statement: cause?.statement,
    status: cause?.status,
    modelMode: report.model_mode,
  });
  if (!cause?.statement && !report.summary) {
    return <EmptyState title="Report pending" body="The report is written when the run finishes." />;
  }
  const decision = approval?.decision;
  const executed = data.tool_calls.find((call) => !call.dry_run && call.status === "ok");
  const actionName = lookupTool(plan?.tool || executed?.tool).name;
  const simulated = data.incident.mode === "sandbox" || data.incident.data_origin === "simulated";

  return (
    <article className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Incident report</h2>
          <div className="flex flex-wrap gap-2">
            {cause?.status ? <Badge>{lookupStatus(cause.status).label}</Badge> : null}
            {recovery?.checked ? (
              <Badge className={recovery.recovered ? "border-success/40 text-success" : "border-critical/40 text-critical"}>
                {recovery.recovered ? "recovery passed" : "recovery failed"}
              </Badge>
            ) : null}
            {simulated ? <Badge>simulated</Badge> : <Badge>real evidence</Badge>}
          </div>
        </div>
        <p className="mt-4 text-sm leading-7">{lead(data)}</p>
        <ul className="mt-4 list-disc space-y-1 pl-5 text-sm leading-6">
          <li>{data.incident.title}</li>
          <li>{finding.headline}{finding.detail ? ` ${finding.detail}` : ""}</li>
          <li>{outcomeLine(data, "Read the report.")}</li>
        </ul>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button
            variant="quiet"
            size="sm"
            onClick={() => {
              void navigator.clipboard.writeText(lead(data)).then(
                () => toast.success("Summary copied"),
                () => toast.error("Could not copy the summary"),
              );
            }}
          >
            Copy summary
          </Button>
          <Button variant="quiet" size="sm" onClick={() => window.print()}>
            Print / export
          </Button>
        </div>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Root cause</h3>
          {cause?.status === "plausible" ? <p className="mt-2 text-sm">Leading hypothesis, not verified.</p> : null}
          <p className="mt-2 text-sm leading-6">{finding.headline}</p>
          {finding.detail ? <p className="mt-2 text-sm text-muted">{finding.detail}</p> : null}
          {cause?.category ? <p className="mt-3 text-sm text-muted">{causeCopy[cause.category]?.title || humanize(cause.category)}</p> : null}
          <p className="mt-2 text-sm text-muted">Service · {data.incident.service || data.incident.service_key}</p>
        </Card>
        <Card>
          <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Response</h3>
          <dl className="mt-2 space-y-2 text-sm">
            <Row label="Decision" value={decision ? lookupStatus(decision).label : "No human decision was required"} />
            <Row label="Action" value={plan?.tool || executed?.tool ? actionName : "None executed"} />
            <Row label="Reason" value={plan?.reason} />
            <Row label="Risk" value={plan?.risk} />
            <Row label="Impact" value={plan?.impact} />
            <Row label="Rollback" value={plan?.rollback} />
            {approval?.comment ? <Row label="Comment" value={approval.comment} /> : null}
          </dl>
        </Card>
      </div>
      <Card>
        <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Evidence cited</h3>
        {claims.length === 0 ? <p className="mt-2 text-sm text-muted">No evidence was cited in the final report.</p> : null}
        <ul className="mt-3 space-y-3">
          {claims.map((claim) => (
            <li key={claim.evidence_ids.join("-") + claim.text} className="border-l-2 border-accent pl-3">
              <p className="text-sm leading-6">{claim.text}</p>
              {findingStatusLabel(claim.verification_status, claim.classification) ? (
                <Badge className="mt-2">{findingStatusLabel(claim.verification_status, claim.classification)}</Badge>
              ) : null}
              {claim.classification ? <p className="mt-1 text-xs uppercase tracking-wide text-muted">{claim.classification}</p> : null}
              {(claim.missing_evidence ?? []).length ? (
                <p className="mt-1 text-xs text-muted">Missing evidence: {claim.missing_evidence?.join("; ")}</p>
              ) : null}
              {(claim.supporting_quotes ?? []).slice(0, 2).map((quote) => (
                <p key={quote} className="mt-1 text-xs text-muted">“{quote}”</p>
              ))}
              <div className="mt-2 flex flex-wrap gap-1">
                {claim.evidence_ids.map((id) => (
                  <button key={id} type="button" className="rounded-full border border-border px-2 py-0.5 font-mono text-xs" onClick={() => onCite(id)}>
                    {id}
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      </Card>
      <Card>
        <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Recovery</h3>
        <p className="mt-2 text-sm leading-6">
          {recovery?.summary ||
            (recovery?.checked
              ? recovery.recovered
                ? "Recovery verification passed."
                : "Recovery verification failed. The fault was still present after the action."
              : "Recovery was not checked. No action was executed.")}
        </p>
      </Card>
      {report.injection_detected ? (
        <Card>
          <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Untrusted content</h3>
          <p className="mt-2 text-sm leading-6">A log line looked like an instruction. It was kept as data and was not followed.</p>
        </Card>
      ) : null}
      {report.narrative ? (
        <Card>
          <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Model wording</h3>
          <p className="mt-2 text-sm leading-6 text-muted">{report.narrative}</p>
          <p className="mt-2 text-xs text-muted">This sentence does not add facts. The sections above are the record.</p>
        </Card>
      ) : null}
      {report.sections ? (
        <div className="grid gap-3">
          {Object.entries(report.sections).map(([key, value]) => (
            <Card key={key}>
              <h3 className="text-xs font-medium uppercase tracking-wide text-muted">{humanize(key)}</h3>
              <p className="mt-2 whitespace-pre-wrap text-sm leading-6">{value}</p>
            </Card>
          ))}
        </div>
      ) : null}
      {(report.conflicts ?? []).length ? (
        <Card>
          <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Conflicts</h3>
          <ul className="mt-3 space-y-3">
            {(report.conflicts ?? []).map((item) => (
              <li key={item.summary} className="text-sm leading-6">
                <p>{item.summary}</p>
                <p className="text-xs text-muted">{item.evidence_ids.join(", ")}{item.chosen_source ? "" : " · no source was chosen"}</p>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      {(report.evidence_requests ?? []).length ? (
        <Card>
          <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Evidence still needed</h3>
          <ul className="mt-3 space-y-3">
            {(report.evidence_requests ?? []).map((item) => (
              <li key={item.artifact} className="text-sm leading-6">
                <p>{item.artifact}</p>
                <p className="text-xs text-muted">{item.why}{item.time_range ? ` · ${item.time_range}` : ""}</p>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
    </article>
  );
}

function RecommendationList({ items }: { items: Recommendation[] }) {
  if (!items.length) return null;
  return (
    <div className="grid gap-3">
      {items.map((item) => (
        <Card key={item.priority + item.description}>
          <p className="text-xs uppercase tracking-[0.14em] text-muted">{item.priority} · {item.complexity || "unspecified"} complexity · approval {item.approval || "required"} · not executed</p>
          <h2 className="mt-2 text-sm font-medium">{item.description}</h2>
          {item.rationale ? <p className="mt-2 text-sm text-muted">{item.rationale}</p> : null}
          <dl className="mt-3 grid gap-2 text-xs text-muted md:grid-cols-2">
            <div><dt className="uppercase">Expected</dt><dd>{item.expected_outcome}</dd></div>
            <div><dt className="uppercase">Risk</dt><dd>{item.risk}</dd></div>
            <div><dt className="uppercase">Rollback</dt><dd>{item.rollback}</dd></div>
            <div><dt className="uppercase">Verification</dt><dd>{item.verification}</dd></div>
          </dl>
        </Card>
      ))}
    </div>
  );
}

function lead(data: IncidentDetail): string {
  const report = data.report;
  const cause = report.root_cause;
  const statement = cause?.statement || "";
  const parts: string[] = [];
  const finding = explainFinding({
    category: cause?.category,
    statement: cause?.statement,
    status: cause?.status,
    modelMode: report.model_mode,
  });
  if (finding.headline) {
    parts.push(`${data.incident.title}. ${finding.headline} ${finding.detail}`.trim());
  } else if (statement) {
    parts.push(`${data.incident.title}. ${statement}`);
  } else if (report.summary) {
    return report.summary;
  }
  const decision = report.approval?.decision;
  if (decision === "approve" && report.remediation?.tool) {
    parts.push(`The approved action was ${lookupTool(report.remediation.tool).name}.`);
  }
  if (decision === "reject") parts.push("The proposed action was rejected and was not executed.");
  if (decision === "request_changes") parts.push("The reviewer requested changes. No action was executed.");
  if (report.recovery?.summary) parts.push(report.recovery.summary);
  else if (report.recovery?.checked) {
    parts.push(report.recovery.recovered ? "Recovery verification passed." : "Recovery verification failed. The fault was still present after the action.");
  }
  if (report.injection_detected) {
    parts.push("A log line matched a prompt-injection pattern and was ignored as an instruction.");
  }
  return parts.join(" ");
}

function text(value: unknown): string {
  if (value == null || value === "") return "";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

function Row({ label, value }: { label: string; value?: string }) {
  return (
    <div>
      <dt className="text-xs uppercase text-muted">{label}</dt>
      <dd>{value || "—"}</dd>
    </div>
  );
}
