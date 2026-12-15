"use client";

import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { Copy, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { CodeBlock } from "@/components/app/incident/follow-up/code-block";
import { EvidenceChips } from "@/components/app/incident/follow-up/evidence-chips";
import { KeyPoints } from "@/components/app/incident/follow-up/key-points";
import { LogTable } from "@/components/app/incident/follow-up/log-table";
import { TrustBadge } from "@/components/app/incident/follow-up/trust-badge";
import { followUpCopy, suggestedQuestions } from "@/lib/copy/follow-up";
import { relativeTime } from "@/lib/copy";
import type { EvidenceRef, ParsedReply } from "@/lib/followup/parse-reply";
import { parseFollowUpReply, type GroundingHint } from "@/lib/followup/parse-reply";

function RichAnswer({ text, refs, onOpen }: { text: string; refs: EvidenceRef[]; onOpen: (ref: EvidenceRef) => void }) {
  const parts = text.split(/(\d+(?:\.\d+)?\s*ms|\bev-[a-z0-9-]+\b)/gi);
  return (
    <p className="max-w-[70ch] text-base leading-relaxed text-text">
      {parts.map((part, index) => {
        const ref = refs.find((item) => item.id.toLowerCase() === part.toLowerCase());
        if (ref) {
          return (
            <button key={index} type="button" className="mx-0.5 rounded bg-elevated px-1 font-mono text-[0.85em]" onClick={() => onOpen(ref)}>
              [{ref.n}]
            </button>
          );
        }
        if (/ms$/i.test(part.trim()) && /\d/.test(part)) {
          return (
            <span key={index} className="mx-0.5 rounded bg-elevated px-1 font-mono text-[0.85em]">
              {part}
            </span>
          );
        }
        return <span key={index}>{part}</span>;
      })}
    </p>
  );
}

function Detail({ title, count, children }: { title: string; count?: number; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="border-t border-border pt-2">
      <button type="button" className="flex items-center gap-2 text-xs text-muted hover:text-text" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
        {open ? followUpCopy.hideDetails : followUpCopy.showDetails}: {title}
        {count ? <span className="rounded-full bg-elevated px-1.5 text-[10px]">{count}</span> : null}
      </button>
      <div className={`grid transition-[grid-template-rows] duration-200 motion-reduce:transition-none ${open ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
        <div className="overflow-hidden">
          <div className="pt-2">{open ? children : null}</div>
        </div>
      </div>
    </div>
  );
}

export function AnswerCard({
  id,
  text,
  at,
  grounding,
  onOpen,
  onSuggest,
  onOpenTab,
}: {
  id: string;
  text: string;
  at: string;
  grounding?: GroundingHint;
  onOpen: (ref: EvidenceRef) => void;
  onSuggest: (value: string) => void;
  onOpenTab?: () => void;
}) {
  const parsed = useMemo(() => parseFollowUpReply(text, grounding), [text, grounding]);
  const suggestions = useMemo(() => suggestionChips(parsed), [parsed]);
  const answer = parsed.shortAnswer;
  async function copy() {
    try {
      await navigator.clipboard.writeText(answer || parsed.cleanedLead || parsed.rawText);
      toast.success(followUpCopy.copied);
    } catch {
      toast.error(followUpCopy.copyFailed);
    }
  }
  return (
    <motion.article id={id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }} className="max-w-[70ch] rounded-2xl border border-border bg-surface-2 px-4 py-3 shadow-[inset_3px_0_0_var(--accent)]">
      <header className="flex flex-wrap items-center gap-2">
        <span className="grid h-8 w-8 place-items-center rounded-full bg-accent/15 text-[10px] font-semibold">S</span>
        <span className="text-sm font-medium">{followUpCopy.agentName}</span>
        {parsed.trustBadge ? <TrustBadge /> : null}
        {at ? (
          <time className="text-[11px] text-muted" dateTime={at} title={at}>
            {relativeTime(at)}
          </time>
        ) : null}
        <button type="button" className="ml-auto rounded-lg p-1 text-muted hover:bg-elevated hover:text-text" aria-label={followUpCopy.copyAnswer} onClick={() => void copy()}>
          <Copy size={14} />
        </button>
      </header>
      <div className="mt-3 space-y-3">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">{followUpCopy.shortAnswer}</p>
          {answer ? (
            <div className="mt-1">
              <RichAnswer text={answer} refs={parsed.evidenceRefs} onOpen={onOpen} />
            </div>
          ) : (
            <div className="mt-1 space-y-1">
              <p className="text-xs text-muted">{followUpCopy.summaryUnavailable}</p>
              {parsed.cleanedLead ? <p className="max-w-[70ch] whitespace-pre-wrap text-[15px] leading-6">{parsed.cleanedLead}</p> : null}
            </div>
          )}
        </div>
        <KeyPoints points={parsed.keyPoints} refs={parsed.evidenceRefs} onOpen={onOpen} />
        {parsed.missingEvidence.length ? (
          <div className="rounded-xl bg-elevated/80 px-3 py-2">
            <p className="text-sm font-medium">{followUpCopy.missingBox}</p>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm leading-6 text-muted">
              {parsed.missingEvidence.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        ) : null}
        {parsed.evidenceRefs.length ? (
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">{followUpCopy.evidenceUsed}</p>
            <div className="mt-2">
              <EvidenceChips refs={parsed.evidenceRefs} onOpen={onOpen} />
            </div>
          </div>
        ) : null}
        {parsed.sqlBlocks.map((sql) => (
          <CodeBlock key={sql} text={sql} sql />
        ))}
        {parsed.sections.map((section) => (
          <Detail key={section.id} title={section.title} count={section.body.split("\n").filter(Boolean).length}>
            {section.id === "evidence" && parsed.logLines.length ? <LogTable lines={parsed.logLines} /> : <p className="whitespace-pre-wrap text-sm leading-6 text-muted">{section.body}</p>}
          </Detail>
        ))}
        <Detail title={followUpCopy.rawReply} count={1}>
          <p className="whitespace-pre-wrap text-sm leading-6 text-muted">{parsed.rawText}</p>
        </Detail>
      </div>
      <footer className="mt-3 flex flex-wrap items-center gap-2 border-t border-border pt-3">
        <button type="button" className="text-xs text-muted hover:text-text" onClick={() => void copy()}>
          {followUpCopy.copyAnswer}
        </button>
        {onOpenTab ? (
          <button type="button" className="text-xs text-muted hover:text-text" onClick={onOpenTab}>
            {followUpCopy.openEvidence}
          </button>
        ) : null}
        {suggestions.map((item) => (
          <button key={item} type="button" className="inline-flex items-center gap-1 rounded-full border border-border px-2 py-1 text-xs text-muted hover:text-text" onClick={() => onSuggest(item)}>
            <Sparkles size={12} aria-hidden />
            {item}
          </button>
        ))}
      </footer>
    </motion.article>
  );
}

function suggestionChips(parsed: ParsedReply): string[] {
  const slow = parsed.sqlBlocks.length > 0 || parsed.logLines.some((line) => line.fields.duration_ms);
  const items = slow ? ["Show the slow queries", ...suggestedQuestions] : [...suggestedQuestions];
  return items.slice(0, 3);
}

export function WaitingCard() {
  return (
    <div className="rounded-2xl border border-border bg-surface-2 px-4 py-4" role="status">
      <div className="flex items-center gap-2 text-sm text-muted">
        <span className="inline-flex gap-1" aria-hidden>
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent motion-reduce:animate-none" />
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent motion-reduce:animate-none [animation-delay:120ms]" />
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent motion-reduce:animate-none [animation-delay:240ms]" />
        </span>
        {followUpCopy.reading}
      </div>
      <div className="mt-3 h-4 w-2/3 animate-pulse rounded bg-elevated motion-reduce:animate-none" />
      <div className="mt-2 h-4 w-1/2 animate-pulse rounded bg-elevated motion-reduce:animate-none" />
    </div>
  );
}
