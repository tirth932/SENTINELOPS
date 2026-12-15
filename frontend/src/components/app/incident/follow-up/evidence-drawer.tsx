"use client";

import { toast } from "sonner";
import { Button, Modal } from "@/components/ui";
import { LogTable } from "@/components/app/incident/follow-up/log-table";
import { CodeBlock } from "@/components/app/incident/follow-up/code-block";
import { followUpCopy } from "@/lib/copy/follow-up";
import type { EvidenceRef, LogLine } from "@/lib/followup/parse-reply";
import { looksLikeSql } from "@/lib/followup/sql";

export type StoredEvidence = {
  id: string;
  source_type: string;
  content: string;
  timestamp?: string | null;
};

export function EvidenceDrawer({
  item,
  stored,
  lines,
  onClose,
  onOpenTab,
}: {
  item: EvidenceRef | null;
  stored?: StoredEvidence;
  lines: LogLine[];
  onClose: () => void;
  onOpenTab?: (id: string) => void;
}) {
  const related = item ? lines.filter((line) => !line.evidenceId || line.evidenceId.toLowerCase() === item.id.toLowerCase()) : [];
  const content = stored?.content ?? related.map((line) => line.raw).join("\n");
  async function copyId() {
    if (!item) return;
    try {
      await navigator.clipboard.writeText(item.id);
      toast.success(followUpCopy.idCopied);
    } catch {
      toast.error(followUpCopy.copyFailed);
    }
  }
  return (
    <Modal open={item !== null} onOpenChange={(open) => { if (!open) onClose(); }} title={item ? `Evidence ${item.n}` : followUpCopy.evidenceTitle}>
      {item ? (
        <div className="space-y-3">
          <p className="font-mono text-xs text-muted" title={item.id}>
            {item.id}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="quiet" size="sm" onClick={() => void copyId()}>
              {followUpCopy.copyId}
            </Button>
            {onOpenTab ? (
              <Button type="button" variant="quiet" size="sm" onClick={() => onOpenTab(item.id)}>
                {followUpCopy.openEvidence}
              </Button>
            ) : null}
          </div>
          {related.length ? <LogTable lines={related} /> : null}
          {content ? <CodeBlock text={content} sql={looksLikeSql(content)} /> : null}
        </div>
      ) : null}
    </Modal>
  );
}
