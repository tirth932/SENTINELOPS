import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AnswerCard } from "./answer-card";

const sample = `
This answer uses the stored investigation only.
Verified findings
slow_query (verified): A statement ran longer than its threshold. Cited: ev-11111111-2222-3333-4444-555555555555
Stored SQL: SELECT * FROM orders WHERE id = 1
`.trim();

describe("AnswerCard", () => {
  it("shows the short answer and does not render SQL asterisks as emphasis tags", () => {
    const html = renderToStaticMarkup(
      createElement(AnswerCard, {
        id: "answer-1",
        text: sample,
        at: "2026-12-15T10:00:10Z",
        onOpen: () => undefined,
        onSuggest: () => undefined,
      }),
    );
    expect(html).toContain("A statement ran longer than its threshold.");
    expect(html).toContain("SELECT");
    expect(html).not.toContain("<em");
    expect(html).toContain("Answered from stored evidence only");
  });
});
