import { parseInline, parseReply, type Inline } from "@/lib/reply-format";

function InlineText({ text }: { text: string }) {
  return (
    <>
      {parseInline(text).map((part, index) => (
        <InlinePart key={`${part.type}-${index}`} part={part} />
      ))}
    </>
  );
}

function InlinePart({ part }: { part: Inline }) {
  if (part.type === "strong") return <strong className="font-semibold text-text">{part.text}</strong>;
  if (part.type === "em") return <em className="text-muted">{part.text}</em>;
  if (part.type === "code") return <code className="rounded bg-elevated px-1 font-mono text-[0.85em]">{part.text}</code>;
  return <>{part.text}</>;
}

export function ReplyBody({ text }: { text: string }) {
  const blocks = parseReply(text);
  if (blocks.length === 0) return null;
  return (
    <div className="mt-2 space-y-3 text-sm leading-6">
      {blocks.map((block, index) => {
        if (block.type === "heading") {
          const Tag = block.level === 2 ? "h3" : "h4";
          return (
            <Tag key={index} className="text-sm font-semibold tracking-tight text-text">
              <InlineText text={block.text} />
            </Tag>
          );
        }
        if (block.type === "rule") return <hr key={index} className="border-border" />;
        if (block.type === "list") {
          const Tag = block.ordered ? "ol" : "ul";
          return (
            <Tag key={index} className={block.ordered ? "list-decimal space-y-1 pl-5" : "list-disc space-y-1 pl-5"}>
              {block.items.map((item, itemIndex) => (
                <li key={itemIndex}>
                  <InlineText text={item} />
                </li>
              ))}
            </Tag>
          );
        }
        if (block.type === "table") {
          return (
            <div key={index} className="space-y-2">
            <div className="overflow-x-auto rounded-xl border border-border">
              <table className="w-full min-w-[640px] border-collapse text-left text-xs leading-5">
                <thead className="bg-elevated text-muted">
                  <tr>
                    {block.headers.map((header, headerIndex) => (
                      <th key={headerIndex} className="border-b border-border px-3 py-2 font-semibold">
                        <InlineText text={header} />
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rowIndex) => (
                    <tr key={rowIndex} className="border-t border-border align-top">
                      {block.headers.map((_, cellIndex) => (
                        <td key={cellIndex} className="px-3 py-2">
                          <InlineText text={row[cellIndex] ?? ""} />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {block.cutOff ? (
              <p className="text-xs leading-5 text-muted">The reply stopped before the next step was written, so that step number is left out.</p>
            ) : null}
            </div>
          );
        }
        return (
          <p key={index}>
            <InlineText text={block.text} />
          </p>
        );
      })}
    </div>
  );
}
