import { looksLikeSql } from "@/lib/followup/sql";

export type EvidenceKind = "log" | "metric" | "trace" | "deploy" | "report" | "record";

export type EvidenceRef = {
  id: string;
  n: number;
  kind: EvidenceKind;
  time?: string;
  summary: string;
};

export type LogLine = {
  time: string;
  level: string;
  event: string;
  fields: Record<string, string>;
  raw: string;
  count: number;
  evidenceId?: string;
};

export type KeyPoint = {
  tone: "verified" | "unverified" | "missing";
  text: string;
  refs: number[];
};

export type ReplySection = {
  id: "notes" | "earlier" | "evidence";
  title: string;
  body: string;
};

export type Conclusion = {
  previous?: string;
  requiredEvidence?: string;
  inconclusiveWhen?: string;
  rankingChanged?: string;
  citedEvidence?: string;
  body?: string;
};

export type GroundingHint = {
  accepted?: boolean;
  missing?: string[];
  verified_categories?: string[];
};

export type ParsedReply = {
  trustBadge: boolean;
  shortAnswer: string | null;
  cleanedLead: string | null;
  keyPoints: KeyPoint[];
  verified: string[];
  unverified: string[];
  missingEvidence: string[];
  evidenceRefs: EvidenceRef[];
  sections: ReplySection[];
  conclusion: Conclusion | null;
  logLines: LogLine[];
  sqlBlocks: string[];
  rawText: string;
};

const UUID_ID = /ev-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/i;
const ANY_ID = /ev-[a-z0-9]+(?:-[a-z0-9]+)+/i;
const ID_SCAN = new RegExp(`\\b(?:${UUID_ID.source}|${ANY_ID.source})\\b`, "gi");
const KIND_AFTER = /^\s*\((log|metric|trace|deploy|report|history|record)\)/i;
const LOG_LINE =
  /^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s+(DEBUG|INFO|WARN|WARNING|ERROR|FATAL|CRITICAL|TRACE)\s+(\S+)\s*(.*)$/i;
const FIELD = /([A-Za-z_][\w.]*)=("(?:[^"]*)"|'(?:[^']*)'|\S+)/g;
const SQL_FIELD = /(?:db\.statement|statement|query|stored sql)\s*[:=]\s*/i;

type Bucket = "body" | "notes" | "evidence" | "verified" | "earlier" | "confirmed" | "unknown" | "missing" | "required" | "conclusion";

const empty = (rawText: string): ParsedReply => ({
  trustBadge: false,
  shortAnswer: null,
  cleanedLead: null,
  keyPoints: [],
  verified: [],
  unverified: [],
  missingEvidence: [],
  evidenceRefs: [],
  sections: [],
  conclusion: null,
  logLines: [],
  sqlBlocks: [],
  rawText,
});

function marker(line: string): { bucket: Bucket; rest: string; skip?: boolean; trust?: boolean; conclusionKey?: keyof Conclusion } | null {
  const trimmed = line.trim();
  if (/^this answer uses the stored investigation only\.?$/i.test(trimmed)) return { bucket: "body", rest: "", trust: true, skip: true };
  if (/^previous assistant statements were not used as evidence\.?$/i.test(trimmed)) return { bucket: "body", rest: "", trust: true, skip: true };
  if (/^operator-provided (?:context|hypotheses), unverified$/i.test(trimmed)) return { bucket: "notes", rest: "" };
  if (/^source evidence$/i.test(trimmed)) return { bucket: "evidence", rest: "" };
  if (/^only this section can establish a fact\.?$/i.test(trimmed)) return { bucket: "evidence", rest: "", skip: true };
  if (/^verified findings$/i.test(trimmed)) return { bucket: "verified", rest: "" };
  if (/^previous assistant statements (?:from the saved report )?are conversation context, not evidence/i.test(trimmed)) return { bucket: "earlier", rest: "" };
  if (/^operator question:\s*/i.test(trimmed)) return { bucket: "body", rest: "", skip: true };
  const conclusion = /^previous conclusion \(history\):\s*(.*)$/i.exec(trimmed);
  if (conclusion) return { bucket: "conclusion", rest: conclusion[1].trim(), conclusionKey: "previous" };
  const required = /^required evidence:\s*(.*)$/i.exec(trimmed);
  if (required) return { bucket: "required", rest: required[1].trim(), conclusionKey: "requiredEvidence" };
  const verify = /^required to verify:\s*(.*)$/i.exec(trimmed);
  if (verify) return { bucket: "required", rest: verify[1].trim(), conclusionKey: "requiredEvidence" };
  const inconclusive = /^inconclusive when:\s*(.*)$/i.exec(trimmed);
  if (inconclusive) return { bucket: "required", rest: inconclusive[1].trim(), conclusionKey: "inconclusiveWhen" };
  const ranking = /^ranking changed:\s*(.*)$/i.exec(trimmed);
  if (ranking) return { bucket: "conclusion", rest: ranking[1].trim(), conclusionKey: "rankingChanged" };
  const cited = /^cited evidence:\s*(.*)$/i.exec(trimmed);
  if (cited) return { bucket: "conclusion", rest: cited[1].trim(), conclusionKey: "citedEvidence" };
  const confirmed = /^confirmed:\s*(.*)$/i.exec(trimmed);
  if (confirmed) return { bucket: "confirmed", rest: confirmed[1].trim() };
  const unknown = /^unknown:\s*(.*)$/i.exec(trimmed);
  if (unknown) return { bucket: "unknown", rest: unknown[1].trim() };
  const missing = /^missing evidence:\s*(.*)$/i.exec(trimmed);
  if (missing) return { bucket: "missing", rest: missing[1].trim() };
  return null;
}

function sentences(value: string): string[] {
  return value
    .replace(/\s+/g, " ")
    .split(/(?<=[.!?])\s+/)
    .map((item) => item.trim())
    .filter((item) => item.split(/\s+/).length >= 4 && !UUID_ID.test(item) && !ANY_ID.test(item.replace(UUID_ID, "")));
}

function stripNoise(value: string): string {
  return value
    .replace(/recomputed from stored evidence\./gi, "")
    .replace(/the saved summary was not used\.?/gi, "")
    .replace(/exact measured execution durations from stored evidence:?/gi, "")
    .replace(/stored sql and measured durations:?/gi, "")
    .replace(/\s+/g, " ")
    .trim();
}

function isLogish(line: string): boolean {
  const body = line.replace(new RegExp(`^${UUID_ID.source}\\s*(\\([^)]*\\))?\\s*:?\\s*`, "i"), "").replace(new RegExp(`^${ANY_ID.source}\\s*(\\([^)]*\\))?\\s*:?\\s*`, "i"), "");
  return LOG_LINE.test(body.trim()) || LOG_LINE.test(line.trim());
}

function parseFields(rest: string): Record<string, string> {
  const fields: Record<string, string> = {};
  for (const match of rest.matchAll(FIELD)) {
    fields[match[1]] = match[2].replace(/^["']|["']$/g, "");
  }
  return fields;
}

export function parseLogLine(line: string, evidenceId?: string): LogLine | null {
  const stripped = line.replace(/^\s*\S+\s+\([^)]*\):\s*/, "");
  const fromStripped = LOG_LINE.exec(stripped.trim());
  const match = fromStripped || LOG_LINE.exec(line.trim());
  if (!match) return null;
  return {
    time: match[1],
    level: match[2].toUpperCase() === "WARN" ? "WARNING" : match[2].toUpperCase(),
    event: match[3],
    fields: parseFields(match[4] || ""),
    raw: (fromStripped ? stripped : line).trim(),
    count: 1,
    evidenceId,
  };
}

function parseLog(line: string, evidenceId?: string): LogLine | null {
  return parseLogLine(line, evidenceId);
}

function extractSql(text: string): string[] {
  const blocks: string[] = [];
  for (const line of text.split("\n")) {
    const stored = /stored sql:\s*(.+)$/i.exec(line.trim());
    if (stored && looksLikeSql(stored[1])) blocks.push(stored[1].trim());
    const field = SQL_FIELD.exec(line);
    if (field) {
      const start = field.index + field[0].length;
      const tail = line.slice(start).replace(/\s+(?:duration_ms|query_id|trace_id|span_id|request_id|threshold_ms)\s*[:=].*$/i, "");
      if (looksLikeSql(tail)) blocks.push(tail.trim());
    }
  }
  return [...new Set(blocks)];
}

function kindOf(token: string | undefined): EvidenceKind {
  const value = (token || "").toLowerCase();
  if (value === "metric" || value === "trace" || value === "deploy" || value === "report" || value === "log") return value;
  return "record";
}

function collectRefs(text: string, logs: LogLine[]): EvidenceRef[] {
  const refs: EvidenceRef[] = [];
  const seen = new Set<string>();
  for (const match of text.matchAll(ID_SCAN)) {
    const id = match[0];
    if (seen.has(id.toLowerCase())) continue;
    seen.add(id.toLowerCase());
    const after = text.slice((match.index ?? 0) + id.length);
    const kindMatch = KIND_AFTER.exec(after);
    const log = logs.find((item) => item.evidenceId?.toLowerCase() === id.toLowerCase());
    const window = text.slice(Math.max(0, (match.index ?? 0) - 20), (match.index ?? 0) + id.length + 180).replace(/\s+/g, " ");
    refs.push({
      id,
      n: refs.length + 1,
      kind: kindOf(kindMatch?.[1]) === "record" && log ? "log" : kindOf(kindMatch?.[1]),
      time: log?.time,
      summary: (log?.event || window).slice(0, 140),
    });
  }
  return refs;
}

function refsIn(text: string, refs: EvidenceRef[]): number[] {
  const found: number[] = [];
  for (const ref of refs) {
    if (text.toLowerCase().includes(ref.id.toLowerCase())) found.push(ref.n);
  }
  return found;
}

function pushPoint(points: KeyPoint[], tone: KeyPoint["tone"], text: string, refs: EvidenceRef[]) {
  const cleaned = text.replace(/\s+/g, " ").trim().replace(/[.,;]+$/, "");
  if (cleaned.length < 3) return;
  if (points.some((item) => item.text.toLowerCase() === cleaned.toLowerCase())) return;
  points.push({ tone, text: cleaned, refs: refsIn(text, refs) });
}

export function parseFollowUpReply(text: string, grounding?: GroundingHint | null): ParsedReply {
  const rawText = text ?? "";
  if (!rawText.trim()) return empty(rawText);
  const buckets: Record<Bucket, string[]> = {
    body: [],
    notes: [],
    evidence: [],
    verified: [],
    earlier: [],
    confirmed: [],
    unknown: [],
    missing: [],
    required: [],
    conclusion: [],
  };
  const conclusion: Conclusion = {};
  let trustBadge = false;
  let bucket: Bucket = "body";
  for (const line of rawText.replace(/\r\n/g, "\n").split("\n")) {
    const hit = marker(line.trim());
    if (hit) {
      if (hit.trust) trustBadge = true;
      if (hit.skip && !hit.rest) continue;
      bucket = hit.bucket;
      if (hit.conclusionKey && hit.rest) conclusion[hit.conclusionKey] = hit.rest.replace(/\.$/, "");
      if (hit.rest) buckets[bucket].push(hit.rest);
      continue;
    }
    if (line.trim()) buckets[bucket].push(line.trim());
  }

  const evidenceBody = buckets.evidence.join("\n");
  const logs: LogLine[] = [];
  const seenLogs = new Map<string, LogLine>();
  const evidenceLines = evidenceBody.split("\n").filter(Boolean);
  for (const line of evidenceLines) {
    const idMatch = line.match(ID_SCAN);
    const parsed = parseLog(line, idMatch?.[0]);
    if (!parsed) continue;
    const key = parsed.raw;
    const existing = seenLogs.get(key);
    if (existing) existing.count += 1;
    else {
      seenLogs.set(key, parsed);
      logs.push(parsed);
    }
  }

  const sqlBlocks = extractSql(`${evidenceBody}\n${buckets.body.join("\n")}\n${buckets.verified.join("\n")}`);
  const refs = collectRefs(rawText, logs);
  const points: KeyPoint[] = [];

  for (const line of buckets.verified) {
    if (/^recomputed from stored evidence/i.test(line) || /^the saved summary was not used/i.test(line)) continue;
    const verified = /\(verified\)/i.test(line) || /verified:\s*yes/i.test(line);
    const label = line.replace(/\b[a-z0-9_]+ \(verified\)\s*:\s*/i, "").replace(/\bcited:\s*.+$/i, "");
    const before = points.length;
    pushPoint(points, verified ? "verified" : "unverified", label, refs);
    if (points.length > before) points[points.length - 1].refs = refsIn(line, refs);
  }
  for (const line of buckets.confirmed) pushPoint(points, "verified", line, refs);
  for (const line of buckets.body) {
    if (isLogish(line) || /^(query id|duration|evidence|verified|stored sql):/i.test(line)) continue;
    if (/\bis verified\b|\bverified from\b/i.test(line)) pushPoint(points, "verified", line, refs);
  }
  for (const line of buckets.unknown) pushPoint(points, "unverified", line, refs);
  for (const line of buckets.missing) pushPoint(points, "missing", line, refs);
  for (const line of buckets.required) pushPoint(points, "missing", line, refs);

  const queryBlocks: string[] = [];
  const flat = [...buckets.body, ...buckets.verified, ...buckets.conclusion];
  for (let index = 0; index < flat.length; index += 1) {
    if (!/^query id:/i.test(flat[index])) continue;
    const chunk = [flat[index]];
    while (index + 1 < flat.length && /^(duration|evidence|verified|stored sql):/i.test(flat[index + 1])) {
      index += 1;
      chunk.push(flat[index]);
    }
    queryBlocks.push(chunk.join(" "));
  }
  for (const chunk of queryBlocks) {
    const verified = /verified:\s*yes/i.test(chunk);
    pushPoint(points, verified ? "verified" : "unverified", chunk, refs);
  }

  const missingEvidence = [...buckets.missing, ...buckets.required].map((item) => item.replace(/\.$/, "")).filter(Boolean);
  for (const item of grounding?.missing ?? []) {
    if (item && !missingEvidence.some((existing) => existing.toLowerCase() === item.toLowerCase())) missingEvidence.push(item);
  }
  for (const item of missingEvidence) pushPoint(points, "missing", item, refs);

  const verified = points.filter((item) => item.tone === "verified").map((item) => item.text);
  const unverified = [...buckets.unknown, ...buckets.notes.filter((line) => !/^[\w ]+:/.test(line))];
  for (const category of grounding?.verified_categories ?? []) {
    const label = category.replaceAll("_", " ");
    if (label && !verified.some((item) => item.toLowerCase().includes(label.toLowerCase()))) verified.push(label);
  }

  const answerSources = [
    buckets.verified.filter((line) => !isLogish(line)).join(" "),
    buckets.confirmed.join(" "),
    buckets.conclusion.join(" "),
    buckets.body.filter((line) => !isLogish(line) && !/^(query id|duration|evidence|verified|stored sql):/i.test(line)).join(" "),
  ].map((item) => stripNoise(item.replace(/\b[a-z0-9_]+ \(verified\):\s*/gi, "").replace(/\bcited:\s*\S+/gi, "")));
  const foundSentences = answerSources.flatMap((item) => sentences(item)).slice(0, 2);
  const shortAnswer = foundSentences.join(" ") || null;
  const cleanedLead = shortAnswer ? null : answerSources.find((item) => item.length > 0) || null;

  const sections: ReplySection[] = [];
  const notes = buckets.notes.join("\n").trim();
  const earlier = buckets.earlier.join("\n").trim();
  if (notes) sections.push({ id: "notes", title: "Your notes (unverified)", body: notes });
  if (earlier) sections.push({ id: "earlier", title: "Earlier statements (not evidence)", body: earlier });
  if (logs.length || evidenceBody.trim()) {
    sections.push({ id: "evidence", title: "Full evidence lines", body: evidenceBody.trim() });
  }
  if (Object.values(conclusion).some(Boolean)) {
    conclusion.body = buckets.conclusion.filter((line) => !conclusion.previous || line !== conclusion.previous).join("\n").trim() || undefined;
  }

  if (/stored investigation only|not used as evidence|not evidence/i.test(rawText)) trustBadge = true;

  return {
    trustBadge,
    shortAnswer,
    cleanedLead,
    keyPoints: points,
    verified,
    unverified,
    missingEvidence: [...new Set(missingEvidence)],
    evidenceRefs: refs,
    sections,
    conclusion: Object.values(conclusion).some(Boolean) ? conclusion : null,
    logLines: logs,
    sqlBlocks,
    rawText,
  };
}
