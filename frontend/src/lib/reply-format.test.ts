import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ReplyBody } from "@/components/app/reply-body";
import { parseInline, parseReply } from "./reply-format";

const sample = `
**1. Maximum potential database connections**
Five instances at **30** each is **150**. *Confirmed from stored evidence (ev-operator-a4704d80).*

**5. Confirmed findings vs. assumptions**

- **Confirmed findings**:
  * Pool size is 30 per instance.
  * Connections reached **99/100**.

---

### Prioritized Remediation Plan (no changes executed)

| Priority | Action | Rationale | Risks | Post-fix Verification |
| --- | --- | --- | --- | --- |
| **1** | **Reduce the pool** | Fits the database limit. | Requests may queue. | Connections stay under 90. |
`.trim();

describe("parseReply", () => {
  it("turns bold and italic marks into structured text", () => {
    expect(parseInline("**150** connections, *not in the record*.")).toEqual([
      { type: "strong", text: "150" },
      { type: "text", text: " connections, " },
      { type: "em", text: "not in the record" },
      { type: "text", text: "." },
    ]);
  });

  it("builds a heading, a list, a rule, and a table", () => {
    const blocks = parseReply(
      [
        "### Prioritized plan",
        "",
        "- Reduce the pool",
        "- Audit the code",
        "",
        "---",
        "",
        "| Priority | Action |",
        "| --- | --- |",
        "| **1** | Reduce the pool |",
      ].join("\n"),
    );
    expect(blocks).toEqual([
      { type: "heading", level: 3, text: "Prioritized plan" },
      { type: "list", ordered: false, items: ["Reduce the pool", "Audit the code"] },
      { type: "rule" },
      { type: "table", headers: ["Priority", "Action"], rows: [["**1**", "Reduce the pool"]] },
    ]);
  });

  it("keeps a numbered answer as separate points", () => {
    const blocks = parseReply("**1. Pool size**\nFive times thirty is 150.\n\n**2. Limit**\nThe database allows 100.");
    expect(blocks.map((block) => block.type)).toEqual(["paragraph", "paragraph", "paragraph", "paragraph"]);
    expect(parseInline("**1. Pool size**")).toEqual([{ type: "strong", text: "1. Pool size" }]);
  });

  it("leaves out a step number when the reply stops before that step", () => {
    const blocks = parseReply(
      [
        "| Step | Action | Expected Outcome |",
        "| --- | --- | --- |",
        "| 1 | Collect pool metrics. | See whether the pool is saturated. |",
        "| 2 |",
      ].join("\n"),
    );
    const table = blocks.find((block) => block.type === "table");
    expect(table).toMatchObject({
      rows: [["1", "Collect pool metrics.", "See whether the pool is saturated."]],
      cutOff: true,
    });
    const html = renderToStaticMarkup(createElement(ReplyBody, { text: ["| Step | Action |", "| --- | --- |", "| 1 | Collect pool metrics. |", "| 2 |"].join("\n") }));
    expect(html).toContain("Collect pool metrics.");
    expect(html).toContain("stopped before the next step");
    expect(html).not.toContain(">2<");
  });

  it("renders the follow-up shape without raw markdown marks", () => {
    const blocks = parseReply(sample);
    const table = blocks.find((block) => block.type === "table");
    expect(table).toMatchObject({
      headers: ["Priority", "Action", "Rationale", "Risks", "Post-fix Verification"],
      rows: [["**1**", "**Reduce the pool**", "Fits the database limit.", "Requests may queue.", "Connections stay under 90."]],
    });
    expect(blocks.some((block) => block.type === "heading" && block.text.startsWith("Prioritized"))).toBe(true);
    expect(blocks.some((block) => block.type === "list" && block.items.some((item) => item.startsWith("Pool size")))).toBe(true);

    const html = renderToStaticMarkup(createElement(ReplyBody, { text: sample }));
    expect(html).toContain("<table");
    expect(html).toContain("<strong");
    expect(html).toContain("Confirmed from stored evidence");
    expect(html).not.toContain("**");
    expect(html).not.toContain("| Priority");
    expect(html).not.toContain("###");
  });
});
