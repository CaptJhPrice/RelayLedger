import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import path from "node:path";
import { signIn } from "../helpers";
const execute = promisify(execFile);
const root = path.resolve(import.meta.dirname, "../../..");
const python = path.join(
  root,
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python",
);
async function fixture(eventId: string, outcome: "dead" | "retry_wait") {
  const output = await execute(
    python,
    [
      "-m",
      "tools.ui_fixture",
      "submit",
      "--event-id",
      eventId,
      "--outcome",
      outcome,
    ],
    { cwd: root, timeout: 35000 },
  );
  return JSON.parse(output.stdout) as {
    event_id: string;
    event_ref: string;
    job_id: string;
    worker_id: string;
  };
}
async function cleanup(eventId: string) {
  await execute(
    python,
    ["-m", "tools.ui_fixture", "cleanup", "--event-id", eventId],
    { cwd: root, timeout: 10000 },
  );
}
test("actual delayed work, stale worker and confirmed replay", async ({
  page,
  browser,
}) => {
  test.setTimeout(100000);
  const delayedId = "ui-" + randomUUID().replaceAll("-", "").slice(0, 18);
  const deadId = "ui-" + randomUUID().replaceAll("-", "").slice(0, 18);
  try {
    const delayed = await fixture(delayedId, "retry_wait");
    const dead = await fixture(deadId, "dead");
    await signIn(page);
    await page.getByRole("link", { name: "Queues", exact: true }).click();
    await page
      .getByRole("combobox", { name: "Availability" })
      .selectOption("delayed");
    await page
      .getByRole("combobox", { name: "Consumer route" })
      .selectOption("bookings");
    const delayedLink = page.getByRole("link", {
      name: delayedId,
      exact: true,
    });
    await expect(delayedLink).toBeVisible();
    await expect(page).toHaveURL(/availability=delayed/);
    await delayedLink.click();
    await expect(page).toHaveURL(new RegExp(delayed.event_ref));
    await expect(page.getByRole("heading", { name: delayedId })).toBeVisible();
    await expect(page.getByText("retry wait", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Workers", exact: true }).click();
    const worker = page
      .getByRole("row")
      .filter({ hasText: dead.worker_id.slice(0, 8) });
    await expect(worker.getByText("stale", { exact: true })).toBeVisible({
      timeout: 22000,
    });
    await expect(
      page.getByRole("columnheader", { name: "Tenant claims" }),
    ).toBeVisible();
    await expect(
      page.getByRole("columnheader", { name: "Process / memory" }),
    ).toHaveCount(0);

    const viewer = await browser.newContext();
    try {
      const v = await viewer.newPage();
      await signIn(v, "test-a-viewer");
      await v.getByRole("link", { name: "Dead letters" }).click();
      const row = v
        .getByRole("row")
        .filter({ hasText: dead.job_id.slice(0, 8) });
      await expect(row.getByText("Operator required")).toBeVisible();
      await expect(row.getByRole("button", { name: "Replay" })).toHaveCount(0);
    } finally {
      await viewer.close();
    }

    await page.getByRole("link", { name: "Dead letters" }).click();
    const quarantined = page
      .getByRole("row")
      .filter({ hasText: dead.job_id.slice(0, 8) });
    await expect(quarantined.getByText("http_409")).toBeVisible();
    await quarantined.getByRole("button", { name: "Replay" }).click();
    const dialog = page.getByRole("dialog", { name: "Confirm replay" });
    await expect(dialog).toBeVisible();
    await expect(
      dialog.getByRole("button", { name: "Schedule replay" }),
    ).toBeDisabled();
    await dialog
      .getByLabel("Reason")
      .fill("UI test: inspected quarantined event");
    await dialog.getByRole("checkbox").check();
    let requests = 0;
    page.on("request", (request) => {
      if (request.method() === "POST" && request.url().includes("/replay?"))
        requests++;
    });
    await dialog.getByRole("button", { name: "Schedule replay" }).dblclick();
    await expect(
      page
        .getByRole("status")
        .filter({ hasText: "Replay scheduled for cycle 2" }),
    ).toBeVisible();
    await expect(quarantined).toHaveCount(0);
    expect(requests).toBe(1);
    const tenantId = (await (await page.request.get("/api/v1/me")).json())
      .memberships[0].tenant_id;
    const auditResponse = await page.request.get(
      "/api/v1/audit?tenant_id=" + tenantId,
    );
    expect(auditResponse.ok()).toBeTruthy();
    const audit = (await auditResponse.json()).filter(
      (row: { target_id: string }) => row.target_id === dead.job_id,
    );
    expect(audit).toHaveLength(1);
    expect(audit[0].reason).toBe("UI test: inspected quarantined event");
    await page.goto("/events/" + dead.event_ref);
    await expect(page.getByRole("heading", { name: deadId })).toBeVisible();
    await expect(page.getByText("ready", { exact: true })).toBeVisible();
  } finally {
    await cleanup(delayedId);
    await cleanup(deadId);
  }
});
