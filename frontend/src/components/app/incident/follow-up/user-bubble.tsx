import { relativeTime } from "@/lib/copy";

export function UserBubble({ text, at }: { text: string; at: string }) {
  const initials = "You";
  return (
    <div className="ml-auto flex max-w-[80%] items-start justify-end gap-2">
      <div className="rounded-2xl bg-accent/10 px-4 py-3 text-[15px] leading-6 text-text">
        <p className="whitespace-pre-wrap">{text}</p>
        {at ? (
          <time className="mt-1 block text-[11px] text-muted" dateTime={at} title={at}>
            {relativeTime(at)}
          </time>
        ) : null}
      </div>
      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-accent/15 text-[10px] font-semibold">{initials.slice(0, 1)}</span>
    </div>
  );
}
