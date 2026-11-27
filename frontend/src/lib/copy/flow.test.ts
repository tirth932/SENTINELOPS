import { describe, expect, it } from "vitest";
import { alertsForEvents, deriveFlowState, type FlowEvent } from "./flow";

function event(seq: number, kind: string, agent = "system", extra: Record<string, unknown> = {}, message = ""): FlowEvent {
  return { seq, kind, message, payload: { agent, ...extra } };
}

describe("deriveFlowState", () => {
  it("walks a normal run up to approval", () => {
    const events = [
      event(1, "received"),
      event(2, "planned", "supervisor", { agents: ["log_analyst", "metrics_analyst"] }),
      event(3, "completed", "log_analyst", {}, "Pool timeouts clustered."),
      event(4, "completed", "metrics_analyst", {}, "Pool is 10 of 10."),
      event(5, "correlated", "correlator"),
      event(6, "verified", "verifier", { decision: "supported" }),
      event(7, "planned", "remediation_planner"),
      event(8, "awaiting_approval", "system"),
    ];
    const flow = deriveFlowState(events, "awaiting_approval");
    expect(flow.approvalWaiting).toBe(true);
    expect(flow.stages.find((item) => item.id === "approval")?.state).toBe("waiting");
    expect(flow.stages.find((item) => item.id === "evidence")?.state).toBe("done");
    expect(flow.stages.find((item) => item.id === "execute")?.state).toBe("pending");
    expect(flow.specialists.find((item) => item.id === "log_analyst")?.state).toBe("finished");
    expect(flow.specialists.find((item) => item.id === "trace_analyst")?.state).toBe("not_selected");
    expect(flow.now).toMatch(/approve/i);
  });

  it("counts a second verifier round", () => {
    const events = [
      event(1, "verified", "verifier", { decision: "needs_more" }),
      event(2, "completed", "metrics_analyst", {}, "Still saturated."),
      event(3, "verified", "verifier", { decision: "supported" }),
    ];
    const flow = deriveFlowState(events, "running");
    expect(flow.round).toBe(2);
    expect(flow.verifierDecision).toBe("supported");
  });

  it("skips the fix when evidence is insufficient", () => {
    const events = [
      event(1, "received"),
      event(2, "verified", "verifier", { decision: "insufficient" }),
      event(3, "no_action", "remediation_planner"),
      event(4, "reported", "reporter"),
      event(5, "completed", "system"),
    ];
    const flow = deriveFlowState(events, "completed");
    expect(flow.finished).toBe(true);
    expect(flow.stages.find((item) => item.id === "plan")?.state).toBe("skipped");
    expect(flow.stages.find((item) => item.id === "approval")?.state).toBe("skipped");
    expect(flow.verifierDecision).toBe("insufficient");
  });

  it("skips execution when the person rejects", () => {
    const events = [
      event(1, "awaiting_approval"),
      event(2, "approval", "approval", { decision: "reject" }, "Human decision: reject."),
      event(3, "skipped", "executor"),
      event(4, "reported", "reporter"),
    ];
    const flow = deriveFlowState(events, "escalated");
    expect(flow.stages.find((item) => item.id === "execute")?.state).toBe("skipped");
    expect(flow.now).toMatch(/rejected/i);
  });

  it("records a request for changes without applying a fix", () => {
    const events = [
      event(1, "approval", "approval", { decision: "request_changes" }, "Human decision: request_changes."),
      event(2, "skipped", "executor"),
    ];
    const flow = deriveFlowState(events, "escalated");
    expect(flow.stages.find((item) => item.id === "execute")?.state).toBe("skipped");
    expect(flow.now).toMatch(/changes/i);
  });

  it("marks recovery failed when health is still bad", () => {
    const events = [
      event(1, "executed", "executor"),
      event(2, "verified_recovery", "recovery", { recovered: false }),
    ];
    const flow = deriveFlowState(events, "completed");
    expect(flow.recovered).toBe(false);
    expect(flow.stages.find((item) => item.id === "recovery")?.state).toBe("failed");
    expect(flow.now).toMatch(/not recovered/i);
  });
});

describe("alertsForEvents", () => {
  it("does not emit the same event twice after a replay", () => {
    const events = [event(1, "awaiting_approval", "system"), event(1, "awaiting_approval", "system")];
    const first = alertsForEvents(events, [], "inc-1");
    const second = alertsForEvents(events, first.seen, "inc-1");
    expect(first.alerts).toHaveLength(1);
    expect(second.alerts).toHaveLength(0);
  });
});
