import { followUpCopy, suggestedQuestions } from "@/lib/copy/follow-up";

export function SuggestedQuestions({
  open,
  onPick,
  onToggle,
}: {
  open: boolean;
  onPick: (value: string) => void;
  onToggle: () => void;
}) {
  if (!open) {
    return (
      <button type="button" className="text-xs text-muted hover:text-text" onClick={onToggle}>
        {followUpCopy.suggestions}
      </button>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">{followUpCopy.tryAsking}</span>
      {suggestedQuestions.map((item) => (
        <button key={item} type="button" className="rounded-full border border-border px-2 py-1 text-xs text-muted hover:text-text" onClick={() => onPick(item)}>
          {item}
        </button>
      ))}
    </div>
  );
}
