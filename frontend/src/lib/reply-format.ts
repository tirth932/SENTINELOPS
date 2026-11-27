export type Inline =
  | { type: "text"; text: string }
  | { type: "strong"; text: string }
  | { type: "em"; text: string }
  | { type: "code"; text: string };

export type ReplyBlock =
  | { type: "heading"; level: 2 | 3; text: string }
  | { type: "paragraph"; text: string }
  | { type: "list"; ordered: boolean; items: string[] }
  | { type: "table"; headers: string[]; rows: string[][]; cutOff?: boolean }
  | { type: "rule" };

const inlinePattern = /\*\*([^*]+)\*\*|`([^`]+)`|\*([^*\n]+)\*/g;

export function parseInline(input: string): Inline[] {
  const parts: Inline[] = [];
  let last = 0;
  for (const match of input.matchAll(inlinePattern)) {
    const index = match.index ?? 0;
    if (index > last) parts.push({ type: "text", text: input.slice(last, index) });
    if (match[1] != null) parts.push({ type: "strong", text: match[1] });
    else if (match[2] != null) parts.push({ type: "code", text: match[2] });
    else if (match[3] != null) parts.push({ type: "em", text: match[3] });
    last = index + match[0].length;
  }
  if (last < input.length) parts.push({ type: "text", text: input.slice(last) });
  return parts.filter((part) => part.text.length > 0);
}

function cells(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function isRule(line: string): boolean {
  return /^-{3,}$/.test(line.trim()) || /^\*{3,}$/.test(line.trim());
}

function isTableLine(line: string): boolean {
  const trimmed = line.trim();
  return trimmed.includes("|") && trimmed.startsWith("|");
}

function isTableDivider(line: string): boolean {
  return /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/.test(line.trim());
}

function isBullet(line: string): boolean {
  return /^[-*]\s+\S/.test(line.trim());
}

function isNumbered(line: string): boolean {
  return /^\d+\.\s+\S/.test(line.trim());
}

export function parseReply(source: string): ReplyBlock[] {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReplyBlock[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }
    if (isRule(line)) {
      blocks.push({ type: "rule" });
      index += 1;
      continue;
    }
    const heading = /^(#{2,3})\s+(.+)$/.exec(line.trim());
    if (heading) {
      blocks.push({ type: "heading", level: heading[1].length === 2 ? 2 : 3, text: heading[2] });
      index += 1;
      continue;
    }
    if (isTableLine(line) && index + 1 < lines.length && isTableDivider(lines[index + 1])) {
      const headers = cells(line);
      index += 2;
      const rows: string[][] = [];
      while (index < lines.length && isTableLine(lines[index]) && !isTableDivider(lines[index])) {
        rows.push(cells(lines[index]));
        index += 1;
      }
      let cutOff = false;
      while (rows.length > 0 && rows[rows.length - 1].slice(1).join("").trim() === "") {
        rows.pop();
        cutOff = true;
      }
      blocks.push(cutOff ? { type: "table", headers, rows, cutOff: true } : { type: "table", headers, rows });
      continue;
    }
    if (isBullet(line) || isNumbered(line)) {
      const ordered = isNumbered(line);
      const items: string[] = [];
      while (index < lines.length && (ordered ? isNumbered(lines[index]) : isBullet(lines[index]))) {
        items.push(lines[index].trim().replace(ordered ? /^\d+\.\s+/ : /^[-*]\s+/, ""));
        index += 1;
      }
      blocks.push({ type: "list", ordered, items });
      continue;
    }
    if (/^\*\*[^*]+\*\*$/.test(line.trim())) {
      blocks.push({ type: "paragraph", text: line.trim() });
      index += 1;
      continue;
    }
    const paragraph: string[] = [];
    while (
      index < lines.length &&
      lines[index].trim() &&
      !isRule(lines[index]) &&
      !isBullet(lines[index]) &&
      !isNumbered(lines[index]) &&
      !/^(#{2,3})\s+/.test(lines[index].trim()) &&
      !/^\*\*[^*]+\*\*$/.test(lines[index].trim()) &&
      !(isTableLine(lines[index]) && index + 1 < lines.length && isTableDivider(lines[index + 1]))
    ) {
      paragraph.push(lines[index].trim());
      index += 1;
    }
    blocks.push({ type: "paragraph", text: paragraph.join(" ") });
  }
  return blocks;
}
