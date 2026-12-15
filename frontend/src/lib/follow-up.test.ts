import { describe, expect, it } from "vitest";
import { followUpThread, groupExchanges, reportReply } from "./follow-up";

describe("followUpThread", () => {
  it("is empty when nothing has been said", () => {
    expect(followUpThread([], {})).toEqual([]);
    expect(reportReply(null)).toBe("");
  });

  it("shows the agent's question before your answer", () => {
    const thread = followUpThread(
      [
        { seq: 1, kind: "follow_up", payload: { questions: ["Which service failed?"] }, created_at: "2026-11-26T10:00:00Z" },
        { seq: 2, kind: "question", payload: { text: "Payment service." }, created_at: "2026-11-26T10:01:00Z" },
      ],
      {},
    );
    expect(thread.map((item) => item.role)).toEqual(["agent", "you"]);
    expect(thread[0].text).toBe("Which service failed?");
    expect(thread[1].text).toBe("Payment service.");
  });

  it("places the written report, then later questions and replies", () => {
    const thread = followUpThread(
      [
        { seq: 3, kind: "reported", payload: {}, created_at: "2026-11-26T10:05:00Z" },
        { seq: 4, kind: "question", payload: { text: "Can this happen again?" }, created_at: "2026-11-26T10:06:00Z" },
        { seq: 5, kind: "answer", payload: { text: "The report does not say." }, created_at: "2026-11-26T10:06:02Z" },
      ],
      { summary: "The pool was exhausted." },
    );
    expect(thread.map((item) => [item.role, item.text])).toEqual([
      ["agent", "The pool was exhausted."],
      ["you", "Can this happen again?"],
      ["agent", "The report does not say."],
    ]);
  });

  it("shows a saved follow-up answer after the agent's question", () => {
    const thread = followUpThread(
      [
        { seq: 1, kind: "follow_up", payload: { questions: ["Which database?"] }, created_at: "2026-11-26T10:00:00Z" },
        { seq: 2, kind: "follow_up_answer", payload: { text: "The checkout database." }, created_at: "2026-11-26T10:01:00Z" },
      ],
      {},
    );
    expect(thread.map((item) => [item.role, item.text])).toEqual([
      ["agent", "Which database?"],
      ["you", "The checkout database."],
    ]);
  });

  it("shows missing evidence on an answer that was not accepted", () => {
    const thread = followUpThread(
      [
        {
          seq: 5,
          kind: "answer",
          payload: { text: "The SQL statement is not in the investigation.", grounding: { accepted: false, missing: ["the SQL statement"] } },
          created_at: "2026-11-26T10:06:02Z",
        },
      ],
      {},
    );
    expect(thread[1]?.note || thread[0].note).toContain("the SQL statement");
  });

  it("groups a question with the reply that follows it", () => {
    const thread = followUpThread(
      [
        { seq: 4, kind: "question", payload: { text: "Can this happen again?" }, created_at: "2026-11-26T10:06:00Z" },
        { seq: 5, kind: "answer", payload: { text: "The report does not say." }, created_at: "2026-11-26T10:06:02Z" },
      ],
      {},
    );
    const groups = groupExchanges(thread);
    expect(groups).toHaveLength(1);
    expect(groups[0].you?.text).toBe("Can this happen again?");
    expect(groups[0].agent?.text).toBe("The report does not say.");
  });

  it("ignores a follow-up event that has no question", () => {
    expect(followUpThread([{ seq: 1, kind: "follow_up", payload: { simulated: false }, created_at: "" }], {})).toEqual([]);
  });
});
