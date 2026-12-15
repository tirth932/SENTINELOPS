"use client";

import { useEffect, useRef, useState } from "react";
import { ReplyBody } from "@/components/app/reply-body";
import { Button, Card, TextArea } from "@/components/ui";
import { followUpThread, type ThreadEvent } from "@/lib/follow-up";
import { relativeTime } from "@/lib/copy";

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
}: {
  events: ThreadEvent[];
  report: ReportSlice;
  pending: boolean;
  busy: boolean;
  waiting: boolean;
  onSend: (text: string) => Promise<unknown>;
}) {
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const messages = followUpThread(events, report);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length]);

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Follow-up</h2>
        <p className="mt-1 text-sm text-muted">A finished run can still take another question. The reply is added under it, and you can ask again.</p>
      </div>
      <Card className="space-y-3">
        {messages.length === 0 ? <p className="text-sm text-muted">The reply will appear here. You can ask more once it does.</p> : null}
        <ol className="space-y-3" aria-live="polite">
          {messages.map((message) => (
            <li key={message.id} className={message.role === "you" ? "ml-6 sm:ml-16" : ""}>
              <div className={message.role === "you" ? "rounded-2xl border border-border bg-elevated px-4 py-3" : "rounded-2xl border border-accent/40 bg-accent/5 px-4 py-3"}>
                <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted">{message.role === "you" ? "You" : "Agent"}</p>
                {message.role === "agent" ? <ReplyBody text={message.text} /> : <p className="mt-1 whitespace-pre-wrap text-sm leading-6">{message.text}</p>}
                {message.note ? <p className="mt-2 text-xs text-muted">{message.note}</p> : null}
                {message.at ? (
                  <time className="mt-2 block font-mono text-[11px] text-muted" dateTime={message.at} title={message.at}>
                    {relativeTime(message.at)}
                  </time>
                ) : null}
              </div>
            </li>
          ))}
        </ol>
        <div ref={end} />
        {waiting || sending ? <p className="text-sm text-muted">{sending ? "Sending your message." : "The agent is still working. You can ask when the reply is ready."}</p> : null}
        {pending ? <p className="text-sm text-approval">The agent is waiting for your answer.</p> : null}
        <form
          className="space-y-3 border-t border-border pt-3"
          onSubmit={(event) => {
            event.preventDefault();
            const text = draft.trim();
            if (text.length < 2 || busy || waiting || sending) return;
            setSending(true);
            void onSend(text)
              .then(() => setDraft(""))
              .finally(() => setSending(false));
          }}
        >
          <label htmlFor="follow-up" className="text-xs font-medium uppercase tracking-[0.14em] text-muted">
            {pending ? "Your answer" : "Your question"}
          </label>
          <TextArea
            id="follow-up"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder={pending ? "Answer the question above" : "Ask something else about this reply"}
            disabled={busy || waiting || sending}
          />
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs text-muted">{draft.trim().length < 2 ? "Write at least a few words." : "Send to add it to the thread."}</p>
            <Button type="submit" disabled={busy || waiting || sending || draft.trim().length < 2}>
              {sending ? "Sending" : "Send"}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
