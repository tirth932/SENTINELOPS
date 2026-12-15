export type SqlToken = { type: "keyword" | "string" | "number" | "ident" | "plain"; text: string };

const KEYWORDS = new Set([
  "select",
  "from",
  "where",
  "and",
  "or",
  "join",
  "left",
  "right",
  "inner",
  "outer",
  "on",
  "group",
  "by",
  "order",
  "limit",
  "insert",
  "into",
  "values",
  "update",
  "set",
  "delete",
  "with",
  "as",
  "null",
  "not",
  "in",
  "is",
  "like",
  "between",
  "having",
  "distinct",
  "asc",
  "desc",
  "case",
  "when",
  "then",
  "else",
  "end",
]);

const tokenPattern = /'(?:''|[^'])*'|"(?:[^"]*)"|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][\w$]*\b|\s+|[^\s]/g;

export function tokenizeSql(source: string): SqlToken[] {
  const tokens: SqlToken[] = [];
  for (const match of source.matchAll(tokenPattern)) {
    const text = match[0];
    if (!text) continue;
    if (/^\s+$/.test(text)) {
      tokens.push({ type: "plain", text });
      continue;
    }
    if (text.startsWith("'") || text.startsWith('"')) {
      tokens.push({ type: "string", text });
      continue;
    }
    if (/^\d/.test(text)) {
      tokens.push({ type: "number", text });
      continue;
    }
    if (KEYWORDS.has(text.toLowerCase())) {
      tokens.push({ type: "keyword", text: text.toUpperCase() });
      continue;
    }
    if (/^[A-Za-z_]/.test(text)) {
      tokens.push({ type: "ident", text });
      continue;
    }
    tokens.push({ type: "plain", text });
  }
  return tokens;
}

export function looksLikeSql(value: string): boolean {
  return /\b(select|insert|update|delete|with)\b/i.test(value);
}
