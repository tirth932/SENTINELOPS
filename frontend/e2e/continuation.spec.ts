import { expect, test, type Page } from "@playwright/test";

const incidentId = "00000000-0000-4000-8000-000000000001";

type IncidentBody = {
  incident: Record<string, unknown>;
  run: { status: string; id: string; model_provider: string; model_name: string; usage: Record<string, unknown>; error: string; started_at: string | null; finished_at: string | null };
  tasks: unknown[];
  tool_calls: unknown[];
  evidence: unknown[];
  hypotheses: unknown[];
  approval: { id: string; status: string; payload: Record<string, unknown> } | null;
  follow_up: { status: string; payload: Record<string, unknown> } | null;
  attachments: { id: string; filename: string; media_type: string; size_bytes: number; status: string; error: string }[];
  report: Record<string, unknown>;
  report_status: string;
  events: { seq: number; kind: string; payload: Record<string, unknown>; created_at: string }[];
  needs_continuation: boolean;
};

const detail: IncidentBody = {
  incident: {
    id: incidentId,
    public_id: "INC-1",
    title: "Checkout timeout",
    description: "Customers see a timeout.",
    summary: "",
    severity: "high",
    status: "investigating",
    service: "checkout",
    service_key: "checkout",
    detected_at: "2026-01-01T00:00:00Z",
    data_origin: "simulated",
    scenario_key: "pool",
  },
  run: {
    id: "00000000-0000-4000-8000-000000000002",
    status: "queued",
    model_provider: "deterministic",
    model_name: "rules-v1",
    usage: {},
    error: "",
    started_at: null,
    finished_at: null,
  },
  tasks: [],
  tool_calls: [],
  evidence: [],
  hypotheses: [],
  approval: null,
  follow_up: null,
  attachments: [],
  report: {},
  report_status: "none",
  events: [],
  needs_continuation: true,
};

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").pressSequentially("demo@sentinelops.dev");
  await page.getByRole("textbox", { name: "Password", exact: true }).fill("SentinelDemo!2026");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Command Center" })).toBeVisible({ timeout: 45_000 });
  await dismissTour(page);
}

async function openTab(page: Page, name: string | RegExp) {
  const tab = page.getByRole("tab", { name });
  await tab.evaluate((element) => element.scrollIntoView({ block: "center", inline: "center" }));
  await tab.click();
}

async function dismissTour(page: Page) {
  const skip = page.getByRole("button", { name: "Skip" });
  try {
    await skip.waitFor({ state: "visible", timeout: 1_500 });
    await skip.click();
  } catch {
    // The tour is already dismissed for this browser profile.
  }
}

async function mockIncident(page: Page, state: { body: IncidentBody }) {
  await page.route(`**/api/v1/incidents/${incidentId}`, async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(state.body) });
      return;
    }
    await route.continue();
  });
  await page.route(`**/api/v1/incidents/${incidentId}/events`, async (route) => {
    await route.fulfill({ status: 200, contentType: "text/event-stream", body: ": keepalive\n\n" });
  });
}

test("continuation finishes the visible investigation and does not start a second run", async ({ page }) => {
  await signIn(page);
  const state = { body: clone(detail) };
  let posts = 0;
  let release: () => void = () => {};
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await mockIncident(page, state);
  await page.route(`**/api/v1/incidents/${incidentId}/continuation`, async (route) => {
    posts += 1;
    await gate;
    state.body = clone(detail);
    state.body.run.status = "completed";
    state.body.needs_continuation = false;
    state.body.report = { summary: "The checkout pool was exhausted." };
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "finished" }) });
  });
  await page.goto(`/incidents/${incidentId}`);
  await expect(page.getByRole("heading", { name: "Checkout timeout" })).toBeVisible();
  await expect(page.getByText("Queued", { exact: true }).first()).toBeVisible();
  await expect.poll(() => posts).toBe(1);
  await page.waitForTimeout(1_000);
  expect(posts).toBe(1);
  release();
  await expect(page.getByText("Finished", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("The checkout pool was exhausted.")).toBeVisible();
  await page.waitForTimeout(1_000);
  expect(posts).toBe(1);
});

test("a busy continuation retries and then shows the finished investigation", async ({ page }) => {
  test.setTimeout(30_000);
  await signIn(page);
  const state = { body: clone(detail) };
  let posts = 0;
  await mockIncident(page, state);
  await page.route(`**/api/v1/incidents/${incidentId}/continuation`, async (route) => {
    posts += 1;
    if (posts === 1) {
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        headers: { "Retry-After": "1" },
        body: JSON.stringify({ error: { message: "The run lock is busy. Retry shortly." } }),
      });
      return;
    }
    state.body = clone(detail);
    state.body.run.status = "completed";
    state.body.needs_continuation = false;
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "finished" }) });
  });
  await page.goto(`/incidents/${incidentId}`);
  await expect(page.getByText("Queued", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Finished", { exact: true }).first()).toBeVisible({ timeout: 20_000 });
  expect(posts).toBe(2);
});

test("a failed continuation stays queued until a later attempt finishes", async ({ page }) => {
  test.setTimeout(30_000);
  await signIn(page);
  const state = { body: clone(detail) };
  let posts = 0;
  await mockIncident(page, state);
  await page.route(`**/api/v1/incidents/${incidentId}/continuation`, async (route) => {
    posts += 1;
    if (posts === 1) {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ error: { message: "The investigation could not continue." } }),
      });
      return;
    }
    state.body = clone(detail);
    state.body.run.status = "completed";
    state.body.needs_continuation = false;
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "finished" }) });
  });
  await page.goto(`/incidents/${incidentId}`);
  await expect(page.getByText("Queued", { exact: true }).first()).toBeVisible();
  await page.waitForTimeout(1_000);
  await expect(page.getByText("Finished", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Finished", { exact: true }).first()).toBeVisible({ timeout: 20_000 });
  expect(posts).toBeGreaterThanOrEqual(2);
});

test("a rejected continuation shows the error and leaves the investigation queued", async ({ page }) => {
  await signIn(page);
  const state = { body: clone(detail) };
  await mockIncident(page, state);
  await page.route(`**/api/v1/incidents/${incidentId}/continuation`, async (route) => {
    await route.fulfill({
      status: 422,
      contentType: "application/json",
      body: JSON.stringify({ error: { message: "Continuation was rejected." } }),
    });
  });
  await page.goto(`/incidents/${incidentId}`);
  await expect(page.getByText("Continuation was rejected.")).toBeVisible();
  await expect(page.getByText("Queued", { exact: true }).first()).toBeVisible();
});

test("an unknown incident is refused and a signed-out visit returns to sign in", async ({ page }) => {
  await page.goto(`/incidents/${incidentId}`);
  await expect(page).toHaveURL(/\/login/);
  await signIn(page);
  await page.route(`**/api/v1/incidents/${incidentId}`, async (route) => {
    await route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ error: { message: "Not found." } }) });
  });
  await page.route(`**/api/v1/incidents/${incidentId}/events`, async (route) => {
    await route.fulfill({ status: 404, contentType: "text/plain", body: "no" });
  });
  await page.goto(`/incidents/${incidentId}`);
  await expect(page.getByText("Incident failed to load")).toBeVisible();
});

test("a follow-up answer is sent and remains after refresh", async ({ page }) => {
  await signIn(page);
  const state = { body: clone(detail) };
  state.body.needs_continuation = false;
  state.body.run.status = "awaiting_input";
  state.body.follow_up = { status: "pending", payload: { questions: ["Which database?"] } };
  state.body.events = [
    { seq: 1, kind: "follow_up", payload: { questions: ["Which database?"] }, created_at: "2026-01-01T00:00:00Z" },
  ];
  await mockIncident(page, state);
  await page.route(`**/api/v1/incidents/${incidentId}/follow-ups`, async (route) => {
    const body = route.request().postDataJSON() as { answer: string };
    state.body = clone(state.body);
    state.body.follow_up = null;
    state.body.run.status = "running";
    state.body.events = [
      ...state.body.events,
      { seq: 2, kind: "follow_up_answer", payload: { text: body.answer }, created_at: "2026-01-01T00:01:00Z" },
    ];
    await route.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify({ status: "accepted" }) });
  });
  await page.goto(`/incidents/${incidentId}`);
  await expect(page.getByText("Which database?")).toBeVisible();
  await page.getByLabel("Your answer").fill("The checkout database.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("Answer sent")).toBeVisible();
  await page.reload();
  await dismissTour(page);
  await openTab(page, /Follow-up/);
  await expect(page.getByText("The checkout database.")).toBeVisible();
});

test("an approval rejection is confirmed and recorded", async ({ page }) => {
  await signIn(page);
  const state = { body: clone(detail) };
  state.body.needs_continuation = false;
  state.body.run.status = "awaiting_approval";
  state.body.approval = { id: "00000000-0000-4000-8000-000000000003", status: "pending", payload: { action: "scale_pool", reason: "The pool is full." } };
  await mockIncident(page, state);
  await page.route(`**/api/v1/incidents/${incidentId}/approvals/**`, async (route) => {
    const body = route.request().postDataJSON() as { decision: string };
    expect(body.decision).toBe("reject");
    state.body = clone(state.body);
    state.body.run.status = "completed";
    state.body.approval = { id: state.body.approval?.id ?? "", status: "rejected", payload: state.body.approval?.payload ?? {} };
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "rejected" }) });
  });
  await page.goto(`/incidents/${incidentId}`);
  await dismissTour(page);
  await openTab(page, /remediation/i);
  await expect(page.getByText("Approval needed", { exact: true })).toBeVisible();
  await page.getByPlaceholder("Add a note. Required if you request changes or reject.").fill("Do not change production.");
  await page.getByRole("button", { name: "Reject" }).click();
  await page.getByRole("button", { name: "Confirm reject" }).click();
  await expect(page.getByText("Decision recorded")).toBeVisible();
});

test("an attachment upload appears on the incident and survives refresh", async ({ page }) => {
  await signIn(page);
  const state = { body: clone(detail) };
  state.body.needs_continuation = false;
  state.body.run.status = "completed";
  await mockIncident(page, state);
  await page.route(`**/api/v1/incidents/${incidentId}/uploads/prepare`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ mode: "proxy" }) });
  });
  await page.route(`**/api/v1/incidents/${incidentId}/attachments`, async (route) => {
    state.body = clone(state.body);
    state.body.attachments = [{ id: "file-1", filename: "checkout.log", media_type: "text/plain", size_bytes: 20, status: "uploaded", error: "" }];
    await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ id: "file-1", status: "uploaded" }) });
  });
  await page.goto(`/incidents/${incidentId}`);
  await dismissTour(page);
  await openTab(page, "evidence");
  await page.locator("#more-evidence").setInputFiles({
    name: "checkout.log",
    mimeType: "text/plain",
    buffer: Buffer.from("2026-04-12T10:00:00Z ERROR checkout timeout\n"),
  });
  await expect(page.getByText("File uploaded")).toBeVisible();
  await expect(page.getByText("checkout.log")).toBeVisible();
  await page.reload();
  await openTab(page, "evidence");
  await expect(page.getByText("checkout.log")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
