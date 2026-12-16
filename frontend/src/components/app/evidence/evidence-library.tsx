"use client";

import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { EmptyState } from "@/components/app/evidence/empty-state";
import { EvidenceDrawer } from "@/components/app/evidence/evidence-drawer";
import { EvidenceGroup } from "@/components/app/evidence/evidence-group";
import { EvidenceCard } from "@/components/app/evidence/evidence-card";
import { EvidenceOverview } from "@/components/app/evidence/evidence-overview";
import { EvidenceToolbar } from "@/components/app/evidence/evidence-toolbar";
import { PageIntro } from "@/components/app/page-intro";
import { ErrorState, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { evidenceCopy } from "@/lib/copy/evidence";
import { dedupeEvidence, evidenceStats, groupByIncident, normalizeEvidence, type EvidenceCardModel, type EvidenceKind, type RawEvidence } from "@/lib/evidence/normalize";
import type { IncidentBrief } from "@/lib/types";

const kinds: EvidenceKind[] = ["log", "metric", "trace", "deploy", "report", "document", "note"];
const levels = ["INFO", "WARNING", "ERROR", "CRITICAL"];
const FLAT_PAGE = 25;
const LEGEND_KEY = "sentinelops.evidence-legend";
const legendListeners = new Set<() => void>();

function legendShown() {
  try {
    return window.sessionStorage.getItem(LEGEND_KEY) !== "off";
  } catch {
    return true;
  }
}

function hideLegend() {
  try {
    window.sessionStorage.setItem(LEGEND_KEY, "off");
  } catch {
    /* ignore */
  }
  legendListeners.forEach((listener) => listener());
}

type Filters = {
  q: string;
  type: string;
  incident: string;
  status: string;
  source: string;
  level: string;
  sort: string;
  view: string;
  from: string;
  to: string;
  bucket: string;
  evidence: string;
};

function readFilters(params: URLSearchParams): Filters {
  return {
    q: params.get("q") ?? "",
    type: params.get("type") ?? "",
    incident: params.get("incident") ?? "",
    status: params.get("status") ?? "",
    source: params.get("source") ?? "",
    level: params.get("level") ?? "",
    sort: params.get("sort") ?? "newest",
    view: params.get("view") ?? "grouped",
    from: params.get("from") ?? "",
    to: params.get("to") ?? "",
    bucket: params.get("bucket") ?? "",
    evidence: params.get("evidence") ?? "",
  };
}

function levelRank(level?: string): number {
  if (level === "CRITICAL" || level === "FATAL") return 4;
  if (level === "ERROR") return 3;
  if (level === "WARNING") return 2;
  if (level === "INFO") return 1;
  return 0;
}

export function EvidenceLibrary() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const filters = readFilters(params);
  const [draft, setDraft] = useState(filters.q);
  const [committedQuery, setCommittedQuery] = useState(filters.q);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [page, setPage] = useState(1);
  const [cursor, setCursor] = useState(0);
  const searchRef = useRef<HTMLInputElement>(null);
  const stickToCard = useRef(false);
  const legend = useSyncExternalStore(
    (listener) => {
      legendListeners.add(listener);
      return () => legendListeners.delete(listener);
    },
    legendShown,
    () => true,
  );
  if (filters.q !== committedQuery) {
    setCommittedQuery(filters.q);
    if (filters.q !== draft) setDraft(filters.q);
  }
  const evidence = useQuery({ queryKey: ["evidence-library"], queryFn: () => api<{ items: RawEvidence[] }>("/evidence") });
  const incidents = useQuery({ queryKey: ["incidents", "evidence-labels"], queryFn: () => api<{ items: IncidentBrief[] }>("/incidents") });
  const labels = useMemo(() => new Map((incidents.data?.items ?? []).map((item) => [item.id, item])), [incidents.data?.items]);

  const write = useCallback((patch: Record<string, string>) => {
    const next = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(patch)) {
      if (!value) next.delete(key);
      else next.set(key, value);
    }
    if (!("evidence" in patch)) setPage(1);
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }, [params, pathname, router]);

  useEffect(() => {
    if (draft === filters.q) return;
    const timer = window.setTimeout(() => {
      const next = new URLSearchParams(params.toString());
      if (draft) next.set("q", draft);
      else next.delete("q");
      setPage(1);
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    }, 250);
    return () => window.clearTimeout(timer);
  }, [draft, filters.q, params, pathname, router]);

  const cards = useMemo(() => {
    const normalized = (evidence.data?.items ?? []).map((item) => normalizeEvidence(item));
    return dedupeEvidence(normalized);
  }, [evidence.data?.items]);

  const filtered = useMemo(() => {
    const query = filters.q.trim().toLowerCase();
    const rows = cards.filter((item) => {
      if (filters.type && item.kind !== filters.type) return false;
      if (filters.bucket === "signals" && item.kind !== "log" && item.kind !== "metric") return false;
      if (filters.bucket === "docs" && item.kind !== "report" && item.kind !== "document") return false;
      if (filters.incident && item.incidentId !== filters.incident) return false;
      if (filters.status === "verified" && !item.verified) return false;
      if (filters.status === "unverified" && item.verified) return false;
      if (filters.source && item.source !== filters.source) return false;
      if (filters.level && item.level !== filters.level) return false;
      if (filters.from && (!item.time || item.time.slice(0, 10) < filters.from)) return false;
      if (filters.to && (!item.time || item.time.slice(0, 10) > filters.to)) return false;
      if (!query) return true;
      return [item.title, item.summary, item.id, item.shortId, item.raw].join(" ").toLowerCase().includes(query);
    });
    rows.sort((a, b) => {
      if (filters.sort === "severity") return levelRank(b.level) - levelRank(a.level);
      if (!a.time || !b.time) return a.time ? -1 : b.time ? 1 : 0;
      return filters.sort === "oldest" ? a.time.localeCompare(b.time) : b.time.localeCompare(a.time);
    });
    return rows;
  }, [cards, filters]);

  const stats = evidenceStats(cards);
  const groups = groupByIncident(filtered);
  const selected = filtered.find((item) => item.id === filters.evidence || item.ids.includes(filters.evidence))
    ?? cards.find((item) => item.id === filters.evidence || item.ids.includes(filters.evidence))
    ?? null;
  const active = [filters.type, filters.incident, filters.status, filters.source, filters.level, filters.from, filters.to, filters.bucket, filters.q].filter(Boolean).length;

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const typing = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT");
      if (event.key === "/" && !typing) {
        event.preventDefault();
        searchRef.current?.focus();
      }
      if (typing) return;
      if (event.key === "j" || event.key === "k") {
        event.preventDefault();
        stickToCard.current = true;
        setCursor((current) => {
          if (!filtered.length) return 0;
          return event.key === "j" ? Math.min(filtered.length - 1, current + 1) : Math.max(0, current - 1);
        });
      }
      if (event.key === "Enter" && filtered[cursor]) write({ evidence: filtered[cursor].id });
      if (event.key === "Escape") write({ evidence: "" });
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [filtered, cursor, write]);

  const focusedId = filtered[cursor]?.id ?? "";
  useEffect(() => {
    if (!stickToCard.current || !focusedId) return;
    stickToCard.current = false;
    document.getElementById(`evidence-${focusedId}`)?.scrollIntoView({ block: "nearest" });
  }, [focusedId]);

  function labelFor(item: EvidenceCardModel): string {
    return labels.get(item.incidentId)?.public_id || item.incidentId || evidenceCopy.unknownIncident;
  }

  if (evidence.isLoading) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-16" />
        <Skeleton className="h-24" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (evidence.isError) return <ErrorState message={evidenceCopy.loadError} onRetry={() => void evidence.refetch()} />;

  const flat = filtered.slice((page - 1) * FLAT_PAGE, page * FLAT_PAGE);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">{evidenceCopy.title}</h1>
        <PageIntro id="evidence" helpLabel={evidenceCopy.helpTitle} />
      </div>
      <EvidenceOverview
        stats={stats}
        onTotal={() => write({ type: "", bucket: "", status: "" })}
        onIncidents={() => write({ view: "grouped" })}
        onSignals={() => write({ bucket: "signals", type: "" })}
        onDocuments={() => write({ bucket: "docs", type: "" })}
        onUnverified={() => write({ status: "unverified", bucket: "" })}
      />
      {legend ? (
        <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
          <span>{evidenceCopy.legend}</span>
          <button
            type="button"
            className="rounded-full border border-border px-2 py-0.5"
            onClick={hideLegend}
          >
            {evidenceCopy.dismiss}
          </button>
        </p>
      ) : null}
      <EvidenceToolbar
        searchRef={searchRef}
        draft={draft}
        onDraft={setDraft}
        resultCount={filtered.length}
        type={filters.type}
        incident={filters.incident}
        status={filters.status}
        source={filters.source}
        level={filters.level}
        sort={filters.sort}
        from={filters.from}
        to={filters.to}
        grouped={filters.view !== "flat"}
        kinds={kinds}
        levels={levels}
        investigations={(incidents.data?.items ?? []).map((item) => [item.id, `${item.public_id} ${item.title}`])}
        active={active}
        onChange={write}
        onExpand={() => setExpanded(Object.fromEntries(groups.map((group) => [group.incidentId, true])))}
        onCollapse={() => setExpanded(Object.fromEntries(groups.map((group) => [group.incidentId, false])))}
        onClear={() => { setDraft(""); write({ q: "", type: "", incident: "", status: "", source: "", level: "", from: "", to: "", bucket: "" }); }}
      />
      <p className="text-xs text-muted">{evidenceCopy.cap}</p>
      {cards.length === 0 ? <EmptyState /> : null}
      {cards.length > 0 && filtered.length === 0 ? <EmptyState onClear={() => { setDraft(""); write({ q: "", type: "", incident: "", status: "", source: "", level: "", from: "", to: "", bucket: "" }); }} /> : null}
      {filters.view === "flat" ? (
        <div className="grid gap-3 md:grid-cols-2">
          {flat.map((item) => (
            <EvidenceCard key={item.id} item={item} selected={filters.evidence === item.id} focused={focusedId === item.id} onOpen={() => write({ evidence: item.id })} />
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          {groups.map((group, index) => {
            const brief = labels.get(group.incidentId);
            const open = expanded[group.incidentId] ?? index < 2;
            return (
              <EvidenceGroup
                key={group.incidentId}
                incidentId={group.incidentId}
                title={brief?.public_id || group.incidentId || evidenceCopy.unknownIncident}
                meta={[brief?.title, brief?.severity, brief?.status].filter(Boolean).join(" · ")}
                items={group.items}
                open={open}
                onToggle={() => setExpanded((current) => ({ ...current, [group.incidentId]: !open }))}
                selectedId={filters.evidence}
                focusedId={focusedId}
                onOpen={(id) => write({ evidence: id })}
              />
            );
          })}
        </div>
      )}
      {filters.view === "flat" && filtered.length > FLAT_PAGE ? (
        <div className="flex gap-2 text-sm">
          <button type="button" disabled={page === 1} onClick={() => setPage((value) => value - 1)}>Previous</button>
          <span className="text-muted">{page} / {Math.ceil(filtered.length / FLAT_PAGE)}</span>
          <button type="button" disabled={page * FLAT_PAGE >= filtered.length} onClick={() => setPage((value) => value + 1)}>Next</button>
        </div>
      ) : null}
      <EvidenceDrawer
        item={selected}
        incidentLabel={selected ? labelFor(selected) : ""}
        onClose={() => write({ evidence: "" })}
        onPrevious={() => {
          const index = Math.max(0, filtered.findIndex((item) => item.id === selected?.id) - 1);
          if (filtered[index]) write({ evidence: filtered[index].id });
        }}
        onNext={() => {
          const index = Math.min(filtered.length - 1, filtered.findIndex((item) => item.id === selected?.id) + 1);
          if (filtered[index]) write({ evidence: filtered[index].id });
        }}
      />
      {incidents.isError ? <p className="text-xs text-muted">{evidenceCopy.incidentsNote}</p> : null}
    </div>
  );
}
