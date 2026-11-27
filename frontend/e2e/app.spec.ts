import { expect, test, type Page } from "@playwright/test";

async function expectNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill("demo@sentinelops.dev");
  await page.getByLabel("Password").fill("SentinelDemo!2026");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Command Center" })).toBeVisible();
}

async function go(page: Page, label: string) {
  const link = page.getByRole("link", { name: label });
  if (!(await link.first().isVisible())) {
    await page.getByRole("button", { name: "Open navigation" }).click();
  }
  await link.first().click();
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
  await go(page, "Investigations");
  await expect(page.getByRole("heading", { name: "Investigations" })).toBeVisible();
  await page.getByLabel("Search").fill("Checkout 500s");
  await page.getByRole("link", { name: "Checkout 500s started after the last release" }).click();
  await expect(page.getByRole("button", { name: "Investigate" })).toBeVisible();
  await page.getByRole("tab", { name: "evidence" }).click();
  await expectNoHorizontalOverflow(page);
  await go(page, "Services and Connections");
  await expect(page.getByRole("heading", { name: "Services and Connections" })).toBeVisible();
  await expectNoHorizontalOverflow(page);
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
  await page.getByLabel("Evidence").setInputFiles({ name: "clip.mp4", mimeType: "video/mp4", buffer: Buffer.from("not-a-video") });
  await page.getByRole("button", { name: "Open investigation" }).click();
  await expect(page.getByText(/not supported|Request failed|file type/i).first()).toBeVisible();
});

test("protected routes redirect when signed out", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login/);
});
