import { expect, test } from "@playwright/test";
import { signIn } from "../helpers";
import { reviewLivePage } from "./review";
import path from "node:path";
import { mkdir } from "node:fs/promises";

test("one-click lost acknowledgment shows the eleven independently observed facts", async ({
  page,
  browser,
}) => {
  test.setTimeout(150000);
  await signIn(page, "lab-a-operator", "lab");
  await page.getByRole("link", { name: "Lab", exact: true }).click();
  await expect(page.getByText("Lab enabled", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Start live run" }).click();
  await expect(page).toHaveURL(/run=/);
  const runId = new URL(page.url()).searchParams.get("run");
  if (!runId) throw new Error("Owned run ID missing");
  await expect(
    page.getByText("Independent reconciliation", { exact: true }),
  ).toBeVisible({ timeout: 65000 });
  await expect(page.getByText("11 facts", { exact: true })).toBeVisible();
  await expect(
    page.getByText("Original receipt returned", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Fenced success recorded", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("completed", { exact: true })).toBeVisible({
    timeout: 15000,
  });
  const me = await (await page.request.get("/api/v1/me")).json();
  const tenantId = me.memberships[0].tenant_id;
  const response = await page.request.get(
    "/api/v1/lab/runs/" + runId + "?tenant_id=" + tenantId,
  );
  expect(response.ok()).toBeTruthy();
  const view = await response.json();
  expect(view.run.status).toBe("completed");
  expect(view.events).toBe(1);
  expect(view.attempts).toBe(2);
  expect(view.delivered).toBe(1);
  expect(view.reservations).toBe(1);
  expect(view.facts.map((fact: { key: string }) => fact.key)).toEqual([
    "submission",
    "acceptance",
    "claim",
    "booking",
    "drop",
    "uncertainty",
    "retry",
    "duplicate",
    "reply",
    "success",
    "reconciliation",
  ]);
  const ids = view.facts
    .filter((fact: { receipt_id: string | null }) => fact.receipt_id)
    .map((fact: { receipt_id: string }) => fact.receipt_id);
  expect(new Set(ids).size).toBe(1);
  const capture = path.resolve(import.meta.dirname, "../../../runs/captures");
  await mkdir(capture, { recursive: true });
  await page.evaluate(() => {
    window.scrollTo(0, 0);
    if (document.activeElement instanceof HTMLElement)
      document.activeElement.blur();
  });
  await page.screenshot({
    path: path.join(capture, "P11-live-lab.png"),
    fullPage: true,
  });
  await reviewLivePage(page, "lab-completed");
  const other = await browser.newContext();
  try {
    const otherPage = await other.newPage();
    await signIn(otherPage, "lab-b-admin", "lab");
    const otherMe = await (await otherPage.request.get("/api/v1/me")).json();
    const inaccessible = await otherPage.request.get(
      "/api/v1/lab/runs/" +
        runId +
        "?tenant_id=" +
        otherMe.memberships[0].tenant_id,
    );
    expect(inaccessible.status()).toBe(404);
  } finally {
    await other.close();
  }
});
