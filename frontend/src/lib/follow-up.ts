export type ThreadEvent = {
  seq: number;
  kind: string;
  payload: Record<string, unknown>;
  created_at: string;
};

export type ThreadMessage = {
  id: string;
  role: "agent" | "you";
  text: string;
  at: string;
  note?: string;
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
      const grounding = event.payload.grounding;
      const record = grounding && typeof grounding === "object" ? (grounding as { accepted?: boolean; missing?: unknown }) : null;
      const missing = Array.isArray(record?.missing) ? record.missing.map((item) => String(item)).filter(Boolean) : [];
      const note = missing.length
        ? `Missing evidence: ${missing.join("; ")}`
        : record && record.accepted === false
          ? "Checked against stored evidence. Unsupported claims were not kept."
          : "";
      if (text) messages.push({ id: `answer-${event.seq}`, role: "agent", text, at: event.created_at, note: note || undefined });
    }
  }
  if (!messages.some((item) => item.id.startsWith("report-"))) {
    const text = reportReply(report);
    if (text) messages.unshift({ id: "report", role: "agent", text, at: "" });
  }
  return messages;
}
