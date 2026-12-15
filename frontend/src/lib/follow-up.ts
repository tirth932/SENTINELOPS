export type ThreadEvent = {
  seq: number;
  kind: string;
  payload: Record<string, unknown>;
  created_at: string;
};

export type ThreadGrounding = {
  accepted?: boolean;
  missing?: string[];
  verified_categories?: string[];
};

export type ThreadMessage = {
  id: string;
  role: "agent" | "you";
  text: string;
  at: string;
  note?: string;
  grounding?: ThreadGrounding;
};

export type Exchange = {
  id: string;
  you?: ThreadMessage;
  agent?: ThreadMessage;
  at: string;
};

type ReportSlice = {
  summary?: string;
  narrative?: string;
  root_cause?: { statement?: string };
  recovery?: { summary?: string };
};

export function reportReply(report: ReportSlice | null | undefined): string {
  if (!report) return "";
  const parts = [report.summary, report.root_cause?.statement, report.narrative, report.recovery?.summary]
    .map((item) => (item || "").trim())
    .filter((item, index, all) => item && all.indexOf(item) === index);
  return parts.join("\n\n");
}

function textOf(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

export function followUpThread(events: ThreadEvent[], report: ReportSlice | null | undefined): ThreadMessage[] {
  const messages: ThreadMessage[] = [];
  for (const event of events) {
    if (event.kind === "follow_up") {
      const questions = Array.isArray(event.payload.questions) ? event.payload.questions.map((item) => String(item).trim()).filter(Boolean) : [];
      if (questions.length) {
        messages.push({ id: `ask-${event.seq}`, role: "agent", text: questions.join("\n"), at: event.created_at });
      }
    }
    if (event.kind === "follow_up_answer") {
      const text = textOf(event.payload.text);
      if (text) messages.push({ id: `follow-${event.seq}`, role: "you", text, at: event.created_at });
    }
    if (event.kind === "question") {
      const text = textOf(event.payload.text);
      if (text) messages.push({ id: `you-${event.seq}`, role: "you", text, at: event.created_at });
    }
    if (event.kind === "reported") {
      const text = reportReply(report);
      if (text) messages.push({ id: `report-${event.seq}`, role: "agent", text, at: event.created_at });
    }
    if (event.kind === "answer") {
      const text = textOf(event.payload.text);
      const rawGrounding = groundingRecord(event.payload.grounding);
      const missing = Array.isArray(rawGrounding?.missing) ? rawGrounding.missing.map((item) => String(item)).filter(Boolean) : [];
      const categories = Array.isArray((rawGrounding as { verified_categories?: unknown } | null)?.verified_categories)
        ? ((rawGrounding as { verified_categories?: unknown[] }).verified_categories ?? []).map((item) => String(item)).filter(Boolean)
        : [];
      const note = missing.length
        ? `Missing evidence: ${missing.join("; ")}`
        : rawGrounding && rawGrounding.accepted === false
          ? "Checked against stored evidence. Unsupported claims were not kept."
          : "";
      const grounding = rawGrounding ? { accepted: rawGrounding.accepted, missing, verified_categories: categories } : undefined;
      if (text) messages.push({ id: `answer-${event.seq}`, role: "agent", text, at: event.created_at, note: note || undefined, grounding });
    }
  }
  if (!messages.some((item) => item.id.startsWith("report-"))) {
    const text = reportReply(report);
    if (text) messages.unshift({ id: "report", role: "agent", text, at: "" });
  }
  return messages;
}

function groundingRecord(value: unknown): { accepted?: boolean; missing?: unknown; verified_categories?: unknown } | null {
  return value && typeof value === "object" ? (value as { accepted?: boolean; missing?: unknown; verified_categories?: unknown }) : null;
}

export function groupExchanges(messages: ThreadMessage[]): Exchange[] {
  const groups: Exchange[] = [];
  for (const message of messages) {
    const last = groups[groups.length - 1];
    if (message.role === "you") {
      groups.push({ id: message.id, you: message, at: message.at });
      continue;
    }
    if (last?.you && !last.agent) {
      last.agent = message;
      continue;
    }
    groups.push({ id: message.id, agent: message, at: message.at });
  }
  return groups;
}
