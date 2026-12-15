"use client";

import { useState } from "react";
import { AnswerCard } from "@/components/app/incident/follow-up/answer-card";
import { UserBubble } from "@/components/app/incident/follow-up/user-bubble";
import { followUpCopy } from "@/lib/copy/follow-up";
import { relativeTime } from "@/lib/copy";
import type { Exchange } from "@/lib/follow-up";
import type { EvidenceRef, GroundingHint } from "@/lib/followup/parse-reply";

function clip(value: string, max = 72): string {
  const line = value.replace(/\s+/g, " ").trim();
  return line.length > max ? `${line.slice(0, max).trim()}…` : line;
}

export function ExchangeGroup({
  exchange,
  latest,
  onOpen,
  onSuggest,
  onOpenTab,
}: {
  exchange: Exchange;
  latest: boolean;
  onOpen: (ref: EvidenceRef) => void;
  onSuggest: (value: string) => void;
  onOpenTab?: () => void;
}) {
  const [open, setOpen] = useState(latest);
  const expanded = latest || open;
  if (!expanded) {
    return (
      <button type="button" className="w-full rounded-xl border border-border bg-card/70 px-3 py-2 text-left text-sm text-muted hover:text-text" onClick={() => setOpen(true)}>
        {exchange.you ? `${followUpCopy.youAsked}: ${clip(exchange.you.text)}` : followUpCopy.answer}
        {exchange.agent ? ` · ${followUpCopy.answer}: ${clip(exchange.agent.text)}` : ""}
        {exchange.at ? ` · ${relativeTime(exchange.at)}` : ""}
      </button>
    );
  }
  return (
    <div className="space-y-3">
      {!latest && (exchange.you || exchange.agent) ? (
        <button type="button" className="text-xs text-muted hover:text-text" onClick={() => setOpen(false)}>
          {followUpCopy.hideDetails}
        </button>
      ) : null}
      {exchange.you ? <UserBubble text={exchange.you.text} at={exchange.you.at} /> : null}
      {exchange.agent ? (
        <AnswerCard
          id={exchange.agent.id}
          text={exchange.agent.text}
          at={exchange.agent.at}
          grounding={exchange.agent.grounding as GroundingHint | undefined}
          onOpen={onOpen}
          onSuggest={onSuggest}
          onOpenTab={onOpenTab}
        />
      ) : null}
    </div>
  );
}
