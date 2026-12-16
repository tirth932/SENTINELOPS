"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { CodeBlock } from "@/components/app/incident/follow-up/code-block";
import { evidenceCopy } from "@/lib/copy/evidence";
import type { EvidenceCardModel } from "@/lib/evidence/normalize";
import type { LogLine } from "@/lib/followup/parse-reply";

async function copy(value: string) {
  try {
    await navigator.clipboard.writeText(value);
    toast.success(evidenceCopy.copied);
  } catch {
    toast.error(evidenceCopy.copyFailed);
  }
}

export function EvidenceDrawer({
  item,
  incidentLabel,
  onClose,
  onPrevious,
  onNext,
}: {
  item: EvidenceCardModel | null;
  incidentLabel: string;
  onClose: () => void;
  onPrevious: () => void;
  onNext: () => void;
}) {
  const [tab, setTab] = useState<"overview" | "raw" | "used">("overview");
  const [wrap, setWrap] = useState(false);
  const json = item?.parsed && "formatted" in item.parsed ? item.parsed : null;
  const log = item?.parsed && "event" in item.parsed ? (item.parsed as LogLine) : null;
  return (
    <Dialog.Root open={Boolean(item)} onOpenChange={(open) => { if (!open) onClose(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/50" />
        <Dialog.Content className="fixed inset-x-0 bottom-0 z-50 max-h-[85vh] overflow-auto rounded-t-3xl border border-border bg-bg-secondary p-4 shadow-xl motion-safe:animate-[word-rise_150ms_ease-out] sm:inset-y-0 sm:left-auto sm:right-0 sm:max-h-none sm:w-[min(440px,100vw)] sm:rounded-none sm:rounded-l-3xl">
          {item ? (
            <>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <Dialog.Title className="text-lg font-semibold">{item.title}</Dialog.Title>
                  <p className="mt-1 font-mono text-xs text-muted" title={item.id}>{item.shortId}</p>
                </div>
                <div className="flex gap-1">
                  <button type="button" className="rounded-lg px-2 py-1 text-xs text-muted hover:bg-elevated" onClick={onPrevious} aria-label={evidenceCopy.previous}>↑</button>
                  <button type="button" className="rounded-lg px-2 py-1 text-xs text-muted hover:bg-elevated" onClick={onNext} aria-label={evidenceCopy.next}>↓</button>
                  <Dialog.Close className="rounded-lg p-1 text-muted hover:bg-elevated" aria-label={evidenceCopy.close}><X size={16} /></Dialog.Close>
                </div>
              </div>
              <div className="mt-3 flex gap-2 text-sm" role="tablist">
                {(["overview", "raw", "used"] as const).map((value) => (
                  <button key={value} type="button" role="tab" aria-selected={tab === value} className={tab === value ? "border-b border-accent text-text" : "text-muted"} onClick={() => setTab(value)}>
                    {value === "overview" ? evidenceCopy.overview : value === "raw" ? evidenceCopy.raw : evidenceCopy.usedIn}
                  </button>
                ))}
              </div>
              {tab === "overview" ? (
                <div className="mt-4 space-y-3 text-sm leading-6">
                  <p>{item.summary}</p>
                  <p className="text-muted">{item.verified ? evidenceCopy.verifiedExplain : evidenceCopy.unverifiedExplain}</p>
                  <dl className="grid gap-2">
                    {Object.entries(item.details).map(([key, value]) => (
                      <div key={key} className="grid grid-cols-[8rem_1fr] gap-2">
                        <dt className="text-xs uppercase text-muted">{key.replaceAll("_", " ")}</dt>
                        <dd className="font-mono text-xs">{value}</dd>
                      </div>
                    ))}
                  </dl>
                  {log ? <p className="text-xs text-muted">{log.time} · {log.level} · {log.event}</p> : null}
                </div>
              ) : null}
              {tab === "raw" ? (
                <div className="mt-4 space-y-2">
                  <button type="button" className="text-xs text-muted" onClick={() => setWrap((value) => !value)}>{wrap ? "Scroll lines" : "Wrap lines"}</button>
                  <div className={wrap ? "[&_pre]:whitespace-pre-wrap" : undefined}>
                    <CodeBlock text={json?.formatted || item.raw} />
                  </div>
                </div>
              ) : null}
              {tab === "used" ? (
                <div className="mt-4 space-y-3 text-sm">
                  <p className="text-muted">{evidenceCopy.noCitations}</p>
                  <p>{evidenceCopy.belongsTo}</p>
                  {item.incidentId ? (
                    <Link href={`/incidents/${item.incidentId}`} className="text-accent">{incidentLabel}</Link>
                  ) : (
                    <p className="text-muted">{evidenceCopy.unknownIncident}</p>
                  )}
                  {item.count > 1 ? <p className="text-muted">{item.times.join(", ") || evidenceCopy.repeated(item.count)}</p> : null}
                </div>
              ) : null}
              <div className="mt-6 flex flex-wrap gap-2">
                {item.incidentId ? <Link href={`/incidents/${item.incidentId}`} className="rounded-xl border border-border px-3 py-2 text-sm">{evidenceCopy.openInvestigation}</Link> : null}
                <button type="button" className="rounded-xl border border-border px-3 py-2 text-sm" onClick={() => void copy(`${window.location.origin}/evidence?evidence=${encodeURIComponent(item.id)}`)}>{evidenceCopy.copyLink}</button>
                <button type="button" className="rounded-xl border border-border px-3 py-2 text-sm" onClick={() => void copy(item.raw)}>{evidenceCopy.copyText}</button>
              </div>
            </>
          ) : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
