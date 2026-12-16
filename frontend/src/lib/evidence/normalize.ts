import { parseLogLine, type LogLine } from "@/lib/followup/parse-reply";

export type EvidenceKind = "log" | "metric" | "trace" | "deploy" | "report" | "document" | "note";

export type EvidenceSource = "simulated" | "uploaded" | "agent";

export type RawEvidence = {
  id: string;
  incident_id?: string | null;
  source_type?: string | null;
  content?: string | null;
  simulated?: boolean;
  verification_status?: string | null;
};

export type JsonDoc = {
  valid: boolean;
  fields: Record<string, string>;
  formatted: string;
};

export type EvidenceFact = { label: string; value: string; ratio?: number };

export type NormalizedEvidence = {
  id: string;
  shortId: string;
  kind: EvidenceKind;
  title: string;
  summary: string;
  details: Record<string, string>;
  parsed: LogLine | JsonDoc | null;
  verified: boolean;
  simulated: boolean;
  source: EvidenceSource;
  incidentId: string;
  time?: string;
  contentHash: string;
  raw: string;
  level?: string;
  service?: string;
  facts: EvidenceFact[];
};

export type EvidenceCardModel = NormalizedEvidence & {
  count: number;
  times: string[];
  ids: string[];
  seenIn: number;
};

const KIND_FROM_TYPE: Record<string, EvidenceKind> = {
  log: "log",
  logs: "log",
  metric: "metric",
  metrics: "metric",
  trace: "trace",
  traces: "trace",
  deploy: "deploy",
  deployment: "deploy",
  report: "report",
  document: "document",
  file: "document",
  attachment: "document",
  upload: "document",
  note: "note",
  analysis: "note",
  history: "note",
};

export function shortEvidenceId(id: string): string {
  const body = id.replace(/^ev-/i, "");
  const hex = body.replace(/[^0-9a-f]/gi, "");
  return `EV-${(hex || "000000").slice(0, 6).toUpperCase()}`;
}

export function contentHash(text: string): string {
  const normalized = text.replace(/\s+/g, " ").trim().toLowerCase();
  let hash = 5381;
  for (let i = 0; i < normalized.length; i += 1) hash = (hash * 33) ^ normalized.charCodeAt(i);
  return (hash >>> 0).toString(16);
}

function clip(text: string, max = 80): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > max ? `${flat.slice(0, max - 1)}…` : flat;
}

function kindFrom(sourceType: string | null | undefined, text: string): EvidenceKind {
  const named = KIND_FROM_TYPE[(sourceType || "").toLowerCase()];
  if (named) return named;
  if (parseLogLine(text)) return "log";
  if (/^parsed\b/i.test(text.trim())) return "note";
  const trimmed = text.trim();
  if (trimmed.startsWith("{") || trimmed.startsWith("[")) return trimmed.includes('"summary"') || trimmed.includes('"classification"') ? "report" : "document";
  return "note";
}

function sourceOf(kind: EvidenceKind, simulated: boolean): EvidenceSource {
  if (simulated) return "simulated";
  if (kind === "report" || kind === "document" || kind === "note") return "uploaded";
  return "agent";
}

export function parseJsonDoc(text: string): JsonDoc | null {
  const trimmed = text.trim();
  if (!trimmed.startsWith("{") && !trimmed.startsWith("[")) return null;
  try {
    const value = JSON.parse(trimmed) as unknown;
    const fields: Record<string, string> = {};
    if (value && typeof value === "object" && !Array.isArray(value)) {
      for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
        if (item == null || typeof item === "object") continue;
        fields[key] = String(item);
        if (Object.keys(fields).length >= 8) break;
      }
    }
    return { valid: true, fields, formatted: JSON.stringify(value, null, 2) };
  } catch {
    return { valid: false, fields: {}, formatted: trimmed };
  }
}

function logFacts(line: LogLine): EvidenceFact[] {
  const facts: EvidenceFact[] = [];
  const duration = Number(line.fields.duration_ms);
  const threshold = Number(line.fields.threshold_ms);
  if (Number.isFinite(duration)) {
    const ratio = Number.isFinite(threshold) && threshold > 0 ? duration / threshold : undefined;
    facts.push({
      label: "duration",
      value: Number.isFinite(threshold) ? `${duration} ms · limit ${threshold} ms${ratio ? ` (${ratio.toFixed(1)}×)` : ""}` : `${duration} ms`,
      ratio,
    });
  }
  const used = line.fields.pool_used ?? line.fields.pool;
  const max = line.fields.pool_max;
  if (used && max) facts.push({ label: "pool", value: `${used}/${max}` });
  if (line.fields.error_rate) facts.push({ label: "error rate", value: line.fields.error_rate });
  return facts;
}

function logTitle(line: LogLine, raw: string): string {
  const service = line.fields.service;
  const status = line.fields.status || line.fields.code;
  const named = [line.event, service && service !== line.event ? service : "", status].filter(Boolean);
  if (line.fields.service || line.fields.status || line.fields.duration_ms || line.fields.event) return clip(named.join(" "));
  if (line.event && Object.keys(line.fields).length > 0) return clip(named.join(" "));
  return clip(raw);
}

function logSummary(line: LogLine): string {
  const level = line.level === "WARNING" ? "Warn" : line.level.charAt(0) + line.level.slice(1).toLowerCase();
  const service = line.fields.service;
  const bits = [level, service, line.event.replaceAll("_", " ")].filter(Boolean);
  const fact = logFacts(line)[0];
  return clip([bits.join(" · "), fact?.value].filter(Boolean).join(" · "), 160);
}

function jsonTitle(doc: JsonDoc, raw: string): string {
  const fields = doc.fields;
  const named = fields.title || fields.summary || fields.classification || fields.name;
  return named ? clip(named) : clip(raw);
}

export function normalizeEvidence(item: RawEvidence): NormalizedEvidence {
  const raw = (item.content || "").trim();
  const log = parseLogLine(raw, item.id);
  const json = log ? null : parseJsonDoc(raw);
  const kind = kindFrom(item.source_type, raw);
  const simulated = Boolean(item.simulated);
  const verified = (item.verification_status || "").toLowerCase() === "verified";
  let title = clip(raw || item.id);
  let summary = clip(raw || "No text was stored.", 160);
  let details: Record<string, string> = {};
  let parsed: LogLine | JsonDoc | null = null;
  let time: string | undefined;
  let level: string | undefined;
  let service: string | undefined;
  let facts: EvidenceFact[] = [];
  if (log && (kind === "log" || !item.source_type)) {
    parsed = log;
    title = logTitle(log, raw);
    summary = logSummary(log);
    details = { ...log.fields, level: log.level, event: log.event };
    time = log.time;
    level = log.level;
    service = log.fields.service;
    facts = logFacts(log);
  } else if (json) {
    parsed = json;
    title = json.valid ? jsonTitle(json, raw) : clip(raw);
    summary = json.valid ? clip(Object.entries(json.fields).slice(0, 4).map(([key, value]) => `${key.replaceAll("_", " ")}: ${value}`).join(" · ") || raw, 160) : "This text looks like JSON but could not be read.";
    details = json.fields;
  } else if (/^parsed\b/i.test(raw)) {
    title = clip(raw);
    summary = clip(raw, 160);
  }
  return {
    id: item.id,
    shortId: shortEvidenceId(item.id),
    kind: log && !item.source_type ? "log" : kind,
    title,
    summary,
    details,
    parsed,
    verified,
    simulated,
    source: sourceOf(log && !item.source_type ? "log" : kind, simulated),
    incidentId: item.incident_id || "",
    time,
    contentHash: contentHash(raw),
    raw,
    level,
    service,
    facts,
  };
}

export function dedupeEvidence(items: NormalizedEvidence[]): EvidenceCardModel[] {
  const incidentsByHash = new Map<string, Set<string>>();
  for (const item of items) {
    const set = incidentsByHash.get(item.contentHash) ?? new Set<string>();
    if (item.incidentId) set.add(item.incidentId);
    incidentsByHash.set(item.contentHash, set);
  }
  const groups = new Map<string, EvidenceCardModel>();
  for (const item of items) {
    const key = `${item.incidentId}::${item.contentHash}`;
    const existing = groups.get(key);
    if (!existing) {
      groups.set(key, { ...item, count: 1, times: item.time ? [item.time] : [], ids: [item.id], seenIn: incidentsByHash.get(item.contentHash)?.size ?? 1 });
      continue;
    }
    existing.count += 1;
    existing.ids.push(item.id);
    if (item.time && !existing.times.includes(item.time)) existing.times.push(item.time);
  }
  return [...groups.values()];
}

export type EvidenceGroup = {
  incidentId: string;
  items: EvidenceCardModel[];
  counts: Partial<Record<EvidenceKind, number>>;
};

export function groupByIncident(items: EvidenceCardModel[]): EvidenceGroup[] {
  const groups = new Map<string, EvidenceCardModel[]>();
  for (const item of items) {
    const key = item.incidentId || "unknown";
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return [...groups.entries()].map(([incidentId, rows]) => {
    const counts: Partial<Record<EvidenceKind, number>> = {};
    for (const row of rows) counts[row.kind] = (counts[row.kind] ?? 0) + row.count;
    return { incidentId, items: rows, counts };
  });
}

export type EvidenceStats = {
  total: number;
  incidents: number;
  signals: number;
  documents: number;
  unverified: number;
};

export function evidenceStats(items: EvidenceCardModel[]): EvidenceStats {
  const incidents = new Set(items.map((item) => item.incidentId).filter(Boolean));
  return {
    total: items.reduce((sum, item) => sum + item.count, 0),
    incidents: incidents.size,
    signals: items.filter((item) => item.kind === "log" || item.kind === "metric").reduce((sum, item) => sum + item.count, 0),
    documents: items.filter((item) => item.kind === "report" || item.kind === "document").reduce((sum, item) => sum + item.count, 0),
    unverified: items.filter((item) => !item.verified).reduce((sum, item) => sum + item.count, 0),
  };
}
