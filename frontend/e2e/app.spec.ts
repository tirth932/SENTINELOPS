import { expect, test, type Page } from "@playwright/test";

async function expectNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

async function signIn(page: Page) {
  await page.goto("/login");
  const email = page.getByLabel("Email");
  await email.click();
  // WebKit drops locator.fill on a controlled email input, which leaves the field empty and blocks submit.
  await email.pressSequentially("demo@sentinelops.dev");
  await page.getByRole("textbox", { name: "Password", exact: true }).fill("SentinelDemo!2026");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Command Center" })).toBeVisible({ timeout: 45_000 });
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

function navLink(page: Page, label: string) {
  return page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: label, exact: true }).locator("visible=true");
}

async function go(page: Page, label: string) {
  await dismissTour(page);
  const menu = page.getByRole("button", { name: "Open navigation" });
  if (await menu.isVisible()) await menu.click();
  await navLink(page, label).click();
}

test("landing page explains the product", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /investigation desk/i })).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test("sign in reaches the command center", async ({ page }) => {
  await signIn(page);
  await expect(page.getByText(/simulated/i).first()).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test("incident workspace and service map render", async ({ page }) => {
  await signIn(page);
  await dismissTour(page);
  await go(page, "Investigations");
  await expect(page).toHaveURL(/\/incidents$/);
  await expect(page.getByRole("heading", { level: 1, name: "Investigations", exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "Search" }).fill("Checkout 500s");
  const list = page.getByRole("table", { name: "Investigation list" });
  const row = list.getByRole("row", { name: /Checkout 500s started after the last release/ });
  await expect(row).toBeVisible();
  await expect(row).toContainText("New");
  await row.getByRole("link", { name: "Checkout 500s started after the last release" }).click();
  await expect(page.getByRole("button", { name: "Investigate" })).toBeVisible();
  await page.getByRole("tab", { name: "evidence" }).click();
  await expectNoHorizontalOverflow(page);
  await go(page, "Services and Connections");
  await expect(page.getByRole("heading", { name: "Services and Connections" })).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test("investigations list distinguishes empty, loading, and error", async ({ page }) => {
  await signIn(page);
  await dismissTour(page);
  await go(page, "Investigations");
  await page.getByRole("textbox", { name: "Search" }).fill("zzz-no-such-investigation");
  await expect(page.getByRole("heading", { name: "No incidents match" })).toBeVisible();
  await page.getByRole("textbox", { name: "Search" }).fill("");
  let release: () => void = () => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/v1/incidents?**", async (route) => {
    if (route.request().method() !== "GET") {
      await route.continue();
      return;
    }
    await gate;
    await route.continue();
  });
  await page.getByRole("textbox", { name: "Search" }).fill("Checkout");
  await expect(page.getByRole("status", { name: "Loading investigations" })).toBeVisible();
  release();
  await expect(page.getByRole("table", { name: "Investigation list" })).toBeVisible();
  await page.unroute("**/api/v1/incidents?**");
  await page.route("**/api/v1/incidents?**", (route) =>
    route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ error: { message: "no" } }) }),
  );
  await page.getByRole("textbox", { name: "Search" }).fill("Checkout 500s");
  await expect(page.getByRole("alert").filter({ hasText: "Could not load incidents" })).toBeVisible();
});

test("memory, evaluations, and settings are reachable", async ({ page }) => {
  await signIn(page);
  await go(page, "Memory and Knowledge");
  await expect(page.getByRole("heading", { name: "Memory explorer" })).toBeVisible();
  await go(page, "Evaluation Lab");
  await expect(page.getByRole("heading", { name: "Evaluation lab" })).toBeVisible();
  await go(page, "Settings");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await page.getByRole("button", { name: "Light" }).click();
  await expectNoHorizontalOverflow(page);
});

test("natural language intake rejects an empty form and a bad file type", async ({ page }) => {
  await signIn(page);
  await go(page, "New investigation");
  await expect(page.getByRole("heading", { name: "New investigation" })).toBeVisible();
  await page.getByRole("button", { name: "Open investigation" }).click();
  await expect(page.getByText(/at least a sentence/i).first()).toBeVisible();
  await page.getByLabel("Title").fill("Checkout panel failure");
  await page.getByLabel("What is going wrong?").fill("Checkout fails after the certificate on the panel was rotated.");
  await page.getByLabel("Evidence").setInputFiles({
    name: "clip.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from([0, 0, 0, 0x18, 0x66, 0x74, 0x79, 0x70, 0x69, 0x73, 0x6f, 0x6d]),
  });
  await page.getByRole("button", { name: "Open investigation" }).click();
  await expect(page.getByRole("heading", { name: "New investigation" })).toBeVisible();
  await expect(page.getByText(/not supported|video and executable/i).first()).toBeVisible();
  await page.getByRole("button", { name: "Remove" }).click();
  await expect(page.getByText("clip.mp4")).toHaveCount(0);
});

test("invalid credentials stay on the sign in page", async ({ page }) => {
  await page.goto("/login");
  const email = page.getByLabel("Email");
  await email.click();
  await email.pressSequentially("demo@sentinelops.dev");
  await page.getByRole("textbox", { name: "Password", exact: true }).fill("not-the-demo-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText(/incorrect/i)).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("a session survives reload and logout returns to sign in", async ({ page }) => {
  await signIn(page);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Command Center" })).toBeVisible();
  await page.getByRole("banner").getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login/);
});

test("protected routes redirect when signed out", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login/);
});

test("a log upload reaches a finished investigation", async ({ page }) => {
  test.setTimeout(240_000);
  await signIn(page);
  await dismissTour(page);
  await go(page, "New investigation");
  await dismissTour(page);
  await page.getByLabel("Title").fill("Checkout timeout after deploy");
  await page.getByLabel("What is going wrong?").fill("Checkout started returning upstream timeouts after the last deploy.");
  await page.locator("#files").setInputFiles({
    name: "checkout.log",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "2026-04-12T10:00:00Z ERROR checkout upstream timed out after 30s\n2026-04-12T10:00:01Z ERROR checkout upstream timed out after 30s\n",
    ),
  });
  await page.getByRole("button", { name: "Open investigation" }).click();
  await expect(page.getByRole("button", { name: "Investigate" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("tab", { name: "evidence" }).click();
  await expect(page.getByText(/Received|Extracting|Ready/).first()).toBeVisible();
  await page.getByRole("button", { name: "Investigate" }).click();
  await expect(page.getByRole("button", { name: /investigate/i })).toBeEnabled({ timeout: 90_000 });
  await expect(page.getByText(/upstream|timeout|supported|plausible/i).first()).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: /investigate/i })).toBeEnabled({ timeout: 30_000 });
  await page.getByRole("tab", { name: /Follow-up/ }).click();
  const pending = page.getByLabel("Your answer");
  if (await pending.isVisible()) {
    await pending.fill("The checkout upstream timeout line is the failure.");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByText("The checkout upstream timeout line is the failure.")).toBeVisible();
    await expect(page.getByLabel("Your question")).toBeEnabled({ timeout: 120_000 });
  }
  await page.getByRole("tab", { name: /Follow-up/ }).click();
  const question = "Which line shows the upstream timeout?";
  await page.getByLabel("Your question").fill(question);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("Reply added")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(question)).toBeVisible();
  await expectNoHorizontalOverflow(page);
});
