import { AlertTriangle, Check, CircleHelp } from "lucide-react";
import { EvidenceChips } from "@/components/app/incident/follow-up/evidence-chips";
import { followUpCopy } from "@/lib/copy/follow-up";
import type { EvidenceRef, KeyPoint } from "@/lib/followup/parse-reply";

const toneIcon = {
  verified: Check,
  unverified: AlertTriangle,
  missing: CircleHelp,
} as const;

const toneClass = {
  verified: "text-success",
  unverified: "text-warning",
  missing: "text-muted",
} as const;

export function KeyPoints({
  points,
  refs,
  onOpen,
}: {
  points: KeyPoint[];
  refs: EvidenceRef[];
  onOpen: (ref: EvidenceRef) => void;
}) {
  const visible = points.slice(0, 5);
  if (!visible.length) return null;
  return (
    <div>
      <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">{followUpCopy.keyPoints}</p>
      <ul className="mt-2 space-y-2">
        {visible.map((point) => {
          const Icon = toneIcon[point.tone];
          const cited = refs.filter((ref) => point.refs.includes(ref.n));
          return (
            <li key={`${point.tone}-${point.text}`} className="flex items-start gap-2 text-[15px] leading-6">
              <Icon size={16} className={`mt-1 shrink-0 ${toneClass[point.tone]}`} aria-hidden />
              <span>
                <span className="sr-only">{followUpCopy[point.tone]}. </span>
                {point.text}
                {cited.length ? (
                  <span className="ml-2 inline-flex align-middle">
                    <EvidenceChips refs={cited} onOpen={onOpen} />
                  </span>
                ) : null}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
