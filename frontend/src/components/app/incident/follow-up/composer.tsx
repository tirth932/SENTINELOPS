"use client";

import { useEffect, useRef } from "react";
import { Loader2 } from "lucide-react";
import { Button, fieldClass } from "@/components/ui";
import { SuggestedQuestions } from "@/components/app/incident/follow-up/suggested-questions";
import { followUpCopy } from "@/lib/copy/follow-up";
import { cn } from "@/lib/utils";

const LIMIT = 4000;

export function Composer({
  value,
  onChange,
  onSend,
  sending,
  disabled,
  pending,
  attempted,
  suggestionsOpen,
  onToggleSuggestions,
}: {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  sending: boolean;
  disabled: boolean;
  pending: boolean;
  attempted: boolean;
  suggestionsOpen: boolean;
  onToggleSuggestions: () => void;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const node = box.current;
    if (!node) return;
    node.style.height = "auto";
    node.style.height = `${Math.min(144, Math.max(64, node.scrollHeight))}px`;
  }, [value]);
  const tooShort = attempted && value.trim().length < 2;
  const nearLimit = value.length > LIMIT - 400;
  return (
    <form
      className="sticky bottom-0 z-10 space-y-2 border-t border-border bg-bg/90 py-3 backdrop-blur"
      onSubmit={(event) => {
        event.preventDefault();
        if (!disabled && !sending) onSend();
      }}
    >
      <SuggestedQuestions
        open={suggestionsOpen}
        onToggle={onToggleSuggestions}
        onPick={(item) => {
          onChange(item);
          box.current?.focus();
        }}
      />
      {disabled ? <p className="text-sm text-muted">{followUpCopy.unavailable}</p> : null}
      <label htmlFor="follow-up" className="sr-only">
        {pending ? followUpCopy.answerPlaceholder : followUpCopy.placeholder}
      </label>
      <textarea
        id="follow-up"
        ref={box}
        rows={2}
        maxLength={LIMIT}
        value={value}
        disabled={disabled || sending}
        placeholder={pending ? followUpCopy.answerPlaceholder : followUpCopy.placeholder}
        className={cn(fieldClass, "max-h-36 min-h-16 resize-none py-2 leading-6")}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            if (!disabled && !sending) onSend();
          }
        }}
      />
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs text-muted">
          {tooShort ? followUpCopy.tooShort : followUpCopy.keyboard}
          {nearLimit ? ` ${value.length}/${LIMIT}` : ""}
        </p>
        <Button type="submit" disabled={disabled || sending || value.trim().length < 2}>
          {sending ? <Loader2 size={14} className="animate-spin motion-reduce:animate-none" /> : null}
          {sending ? followUpCopy.sending : followUpCopy.send}
        </Button>
      </div>
    </form>
  );
}
