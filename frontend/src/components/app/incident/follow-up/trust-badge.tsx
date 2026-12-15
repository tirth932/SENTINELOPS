import { ShieldCheck } from "lucide-react";
import { followUpCopy } from "@/lib/copy/follow-up";

export function TrustBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-accent/30 bg-accent/10 px-2 py-0.5 text-[11px] font-medium text-text">
      <ShieldCheck size={12} aria-hidden />
      {followUpCopy.trust}
    </span>
  );
}
