import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import path from "node:path";
import { mkdir } from "node:fs/promises";
import { signIn } from "../helpers";

const execute = promisify(execFile);
const root = path.resolve(import.meta.dirname, "../../..");
const python = path.join(
  root,
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python",
);
async function fixture(eventId: string, deliver = false) {
  const args = ["-m", "tools.ui_fixture", "submit", "--event-id", eventId];
  if (deliver) args.push("--deliver");
  const result = await execute(python, args, { cwd: root, timeout: 40000 });
  return JSON.parse(result.stdout) as {
    event_id: string;
    event_ref: string;
    receipt_id?: string;
    generation?: number;
  };
}
async function cleanup(eventId: string) {
  await execute(
    python,
    ["-m", "tools.ui_fixture", "cleanup", "--event-id", eventId],
    { cwd: root, timeout: 10000 },
  );
}

test("overview and live event filters preserve actual receipt and attempt history", async ({
  page,
}) => {
  test.setTimeout(70000);
  const target = "ui-" + randomUUID().replaceAll("-", "").slice(0, 18);
  const other = "ui-" + randomUUID().replaceAll("-", "").slice(0, 18);
  try {
    const delivered = await fixture(target, true);
    await page.setViewportSize({ width: 1440, height: 900 });
    await signIn(page, "test-a-viewer");
    await expect(
      page.getByText("Delivery success", { exact: true }),
    ).toBeVisible();
    const captures = path.join(root, "runs", "captures");
    await mkdir(captures, { recursive: true });
    await page.screenshot({
      path: path.join(captures, "P10-overview.png"),
      fullPage: true,
    });
    await page.getByRole("link", { name: "Events", exact: true }).click();
    await page.getByRole("textbox", { name: "Search event ID" }).fill(target);
    await page.getByRole("button", { name: "Apply search" }).click();
    await expect(
      page.getByRole("link", { name: target, exact: true }),
    ).toBeVisible();
    await fixture(other);
    await page.waitForTimeout(2300);
    await expect(
      page.getByRole("link", { name: target, exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: other, exact: true }),
    ).toHaveCount(0);
    await expect(page).toHaveURL(/external_id=/);
    await page.getByRole("button", { name: "Pause feed" }).click();
    await expect(page.getByText("Feed paused", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Resume feed" }).click();
    await page.getByRole("link", { name: target, exact: true }).click();
    await expect(
      page.getByRole("heading", { name: target, exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Receiver evidence" }),
    ).toBeVisible();
    await expect(
      page.getByText(delivered.receipt_id ?? "missing", { exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: path.join(captures, "P10-event-detail.png"),
      fullPage: true,
    });
    await page.getByRole("link", { name: "Inspect attempts" }).click();
    await expect(
      page.getByRole("heading", { name: "Delivery attempts" }),
    ).toBeVisible();
    await expect(
      page.getByText("Generation " + delivered.generation, { exact: true }),
    ).toBeVisible();
    await page
      .getByText("Generation " + delivered.generation, { exact: true })
      .click();
    await expect(page.getByText("Trace", { exact: true })).toBeVisible();
    await expect(
      page.getByText("receipt_valid", { exact: true }),
    ).toBeVisible();
  } finally {
    await cleanup(target);
    await cleanup(other);
  }
});
