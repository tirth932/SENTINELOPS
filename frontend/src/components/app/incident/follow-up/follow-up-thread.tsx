"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { CircleHelp } from "lucide-react";
import { toast } from "sonner";
import { Composer } from "@/components/app/incident/follow-up/composer";
import { EvidenceDrawer, type StoredEvidence } from "@/components/app/incident/follow-up/evidence-drawer";
import { ExchangeGroup } from "@/components/app/incident/follow-up/exchange-group";
import { WaitingCard } from "@/components/app/incident/follow-up/answer-card";
import { Button } from "@/components/ui";
import { followUpCopy } from "@/lib/copy/follow-up";
import { ApiError } from "@/lib/api";
import { followUpThread, groupExchanges, type ThreadEvent } from "@/lib/follow-up";
import type { EvidenceRef } from "@/lib/followup/parse-reply";
import { parseFollowUpReply } from "@/lib/followup/parse-reply";

type ReportSlice = {
  summary?: string;
  narrative?: string;
  root_cause?: { statement?: string };
  recovery?: { summary?: string };
};

export function FollowUpThread({
  events,
  report,
  pending,
  busy,
  waiting,
  onSend,
  evidence = [],
  onOpenEvidence,
}: {
  events: ThreadEvent[];
  report: ReportSlice;
  pending: boolean;
  busy: boolean;
  waiting: boolean;
  onSend: (text: string) => Promise<unknown>;
  evidence?: StoredEvidence[];
  onOpenEvidence?: (id: string) => void;
}) {
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState("");
  const [attempted, setAttempted] = useState(false);
  const [suggestionsOpen, setSuggestionsOpen] = useState(false);
  const [legend, setLegend] = useState(false);
  const [panel, setPanel] = useState(false);
  const [away, setAway] = useState(false);
  const [selected, setSelected] = useState<EvidenceRef | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const messages = useMemo(() => followUpThread(events, report), [events, report]);
  const exchanges = useMemo(() => groupExchanges(messages), [messages]);
  const asked = messages.some((item) => item.role === "you");
  const parsedAgents = useMemo(
    () => messages.filter((item) => item.role === "agent").map((item) => parseFollowUpReply(item.text, item.grounding)),
    [messages],
  );
  const cited = useMemo(() => {
    const seen = new Map<string, EvidenceRef>();
    for (const parsed of parsedAgents) {
      for (const ref of parsed.evidenceRefs) {
        const key = ref.id.toLowerCase();
        if (!seen.has(key)) seen.set(key, { ...ref, n: seen.size + 1 });
      }
    }
    return [...seen.values()];
  }, [parsedAgents]);
  const logLines = useMemo(() => parsedAgents.flatMap((item) => item.logLines), [parsedAgents]);
  const locked = busy || (waiting && !pending);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length, sending]);

  useEffect(() => {
    function onScroll() {
      const node = end.current;
      if (!node) return;
      setAway(node.getBoundingClientRect().top > window.innerHeight + 48);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [messages.length]);

  function send(text: string) {
    const trimmed = text.trim();
    setAttempted(true);
    if (trimmed.length < 2 || locked || sending) return;
    setSending(true);
    setFailed("");
    void onSend(trimmed)
      .then(() => setDraft(""))
      .catch((error: unknown) => {
        if (error instanceof ApiError && (error.status === 0 || error.status === 503)) return;
        const message = error instanceof Error ? error.message : followUpCopy.sendFailed;
        setFailed(message);
        toast.error(followUpCopy.sendFailed, { action: { label: followUpCopy.retry, onClick: () => send(trimmed) } });
      })
      .finally(() => setSending(false));
  }

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{followUpCopy.heading}</h2>
          <p className="mt-1 max-w-[70ch] text-sm leading-6 text-muted">{followUpCopy.subcopy}</p>
        </div>
        <div className="relative">
          <button type="button" className="rounded-lg p-2 text-muted hover:bg-elevated hover:text-text" aria-label={followUpCopy.legendTitle} aria-expanded={legend} onClick={() => setLegend((value) => !value)}>
            <CircleHelp size={16} />
          </button>
          {legend ? (
            <div className="absolute right-0 z-20 mt-1 w-64 rounded-xl border border-border bg-bg-secondary p-3 text-xs leading-5 shadow-lg">
              <p>{followUpCopy.verified}: {followUpCopy.verifiedHelp}</p>
              <p className="mt-1">{followUpCopy.unverified}: {followUpCopy.unverifiedHelp}</p>
              <p className="mt-1">{followUpCopy.missing}: {followUpCopy.missingHelp}</p>
              <p className="mt-2 text-muted">{followUpCopy.keyboard}</p>
            </div>
          ) : null}
        </div>
      </div>
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1">
          <div className="mx-auto max-w-[760px]">
            <div role="log" aria-live="polite" aria-relevant="additions" className="space-y-3">
              {exchanges.length === 0 ? <p className="text-sm text-muted">{followUpCopy.empty}</p> : null}
              {exchanges.map((exchange, index) => (
                <ExchangeGroup
                  key={exchange.id}
                  exchange={exchange}
                  latest={index === exchanges.length - 1}
                  onOpen={setSelected}
                  onSuggest={setDraft}
                  onOpenTab={onOpenEvidence ? () => onOpenEvidence(cited[0]?.id ?? "") : undefined}
                />
              ))}
              {sending ? <WaitingCard /> : null}
              {failed ? (
                <div className="rounded-xl border border-critical/40 bg-critical/10 px-3 py-2 text-sm" role="alert">
                  <p>{failed}</p>
                  <Button className="mt-2" variant="quiet" size="sm" onClick={() => send(draft)}>
                    {followUpCopy.retry}
                  </Button>
                </div>
              ) : null}
              {pending ? <p className="text-sm text-approval">{followUpCopy.waitingAnswer}</p> : null}
              <div ref={end} />
            </div>
            {away ? (
              <button type="button" className="sticky bottom-24 z-10 mx-auto mt-2 block rounded-full border border-border bg-card px-3 py-1 text-xs" onClick={() => end.current?.scrollIntoView({ block: "nearest" })}>
                {followUpCopy.jumpLatest}
              </button>
            ) : null}
            <Composer
              value={draft}
              onChange={setDraft}
              onSend={() => send(draft)}
              sending={sending}
              disabled={locked}
              pending={pending}
              attempted={attempted}
              suggestionsOpen={suggestionsOpen || !asked}
              onToggleSuggestions={() => setSuggestionsOpen((value) => !value)}
            />
          </div>
        </div>
        <aside className="hidden w-80 shrink-0 self-start rounded-2xl border border-border bg-card/70 p-3 lg:block">
          <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">{followUpCopy.evidenceTitle}</p>
          {cited.length === 0 ? <p className="mt-2 text-sm text-muted">{followUpCopy.evidenceEmpty}</p> : null}
          <ul className="mt-2 space-y-2">
            {cited.map((ref) => (
              <li key={ref.id}>
                <button type="button" className="w-full rounded-xl px-2 py-1 text-left hover:bg-elevated" onClick={() => setSelected(ref)}>
                  <span className="font-mono text-xs">[{ref.n}] {ref.kind}</span>
                  <span className="mt-0.5 block truncate text-xs text-muted">{ref.summary}</span>
                </button>
              </li>
            ))}
          </ul>
        </aside>
      </div>
      <button type="button" className="rounded-full border border-border px-3 py-1 text-xs lg:hidden" onClick={() => setPanel(true)}>
        {followUpCopy.showEvidence} ({cited.length})
      </button>
      {panel ? (
        <div className="fixed inset-x-0 bottom-0 z-30 max-h-[70vh] overflow-auto rounded-t-2xl border border-border bg-bg-secondary p-4 lg:hidden">
          <div className="mb-2 flex items-center justify-between">
            <p className="text-sm font-medium">{followUpCopy.evidenceTitle}</p>
            <button type="button" className="text-xs text-muted" onClick={() => setPanel(false)}>
              {followUpCopy.collapseEvidence}
            </button>
          </div>
          {cited.map((ref) => (
            <button key={ref.id} type="button" className="block w-full py-2 text-left text-sm" onClick={() => { setSelected(ref); setPanel(false); }}>
              [{ref.n}] {ref.kind}
            </button>
          ))}
        </div>
      ) : null}
      <EvidenceDrawer
        item={selected}
        stored={evidence.find((item) => item.id.toLowerCase() === selected?.id.toLowerCase())}
        lines={logLines.filter((line) => !selected || !line.evidenceId || line.evidenceId.toLowerCase() === selected.id.toLowerCase())}
        onClose={() => setSelected(null)}
        onOpenTab={
          onOpenEvidence && selected
            ? (id) => {
                onOpenEvidence(id);
                setSelected(null);
              }
            : undefined
        }
      />
    </div>
  );
}
