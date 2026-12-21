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
test("scoped admin changes persist and audit export enforces access", async ({
  page,
  browser,
}) => {
  test.setTimeout(100000);
  const slug = "ui-tenant-" + randomUUID().replaceAll("-", "").slice(0, 18);
  try {
    await signIn(page, "test-platform");
    await page.getByRole("link", { name: "Tenants", exact: true }).click();
    await page.getByLabel("Tenant slug").fill(slug);
    await page.getByLabel("Initial administrator").fill("test-b-admin");
    await page.getByLabel("Backlog limit", { exact: true }).fill("5");
    await page.getByRole("button", { name: "Create tenant" }).click();
    await expect(
      page.getByRole("status").filter({ hasText: "Workspace created." }),
    ).toBeVisible();
    const row = page.getByRole("row").filter({ hasText: slug });
    await expect(row).toBeVisible();
    const limit = row.getByRole("spinbutton");
    await limit.fill("0");
    expect(
      await limit.evaluate(
        (element) => (element as HTMLInputElement).validity.valid,
      ),
    ).toBe(false);
    await limit.fill("6");
    await row.getByRole("button", { name: "Save" }).click();
    await expect(
      page.getByRole("status").filter({ hasText: "Backlog limit saved." }),
    ).toBeVisible();
    await page.reload();
    await expect(row.getByRole("spinbutton")).toHaveValue("6");
    const listing = await (await page.request.get("/api/v1/tenants")).json();
    const tenantId = listing.find(
      (item: { slug: string }) => item.slug === slug,
    ).tenant_id as string;

    await page.getByRole("button", { name: "Sign out" }).click();
    await signIn(page, "test-b-admin");
    await page.getByLabel("Workspace").selectOption(tenantId);
    await page.getByRole("link", { name: "Tenants", exact: true }).click();
    await page.getByLabel("Principal login").fill("test-a-viewer");
    await page.getByRole("button", { name: "Assign member" }).click();
    await expect(
      page.getByRole("status").filter({ hasText: "Member assigned." }),
    ).toBeVisible();
    await expect(
      page.getByRole("row").filter({ hasText: "test-a-viewer" }),
    ).toBeVisible();
    await page.getByLabel("Producer identifier").fill("ui-producer");
    await page.getByRole("button", { name: "Create key" }).click();
    const credential = page.getByRole("dialog", { name: "New credential" });
    await expect(credential).toBeVisible();
    await credential
      .getByRole("button", { name: "Close and clear secret" })
      .click();
    await expect(credential).toHaveCount(0);
    const keyRows = page.getByRole("row").filter({ hasText: "ui-producer" });
    await expect(keyRows).toHaveCount(1);
    page.once("dialog", (dialog) => void dialog.accept());
    await keyRows.getByRole("button", { name: "Rotate" }).click();
    await expect(credential).toBeVisible();
    await credential
      .getByRole("button", { name: "Close and clear secret" })
      .click();
    await expect(keyRows).toHaveCount(2);
    page.once("dialog", (dialog) => void dialog.accept());
    await keyRows.first().getByRole("button", { name: "Revoke" }).click();
    await expect(
      keyRows.first().getByText("revoked", { exact: true }),
    ).toBeVisible();

    await page.getByRole("link", { name: "Settings" }).click();
    await page.getByLabel("Producer", { exact: true }).fill("ui-producer");
    await page.getByLabel("Consumer", { exact: true }).fill("bookings");
    await page.getByLabel("Delivery key identifier").fill("missing-key");
    await page.getByRole("button", { name: "Create route" }).click();
    await expect(page.getByRole("alert")).toBeVisible();
    await page
      .getByRole("button", { name: "Switch to dark theme" })
      .first()
      .click();
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

    await page.getByRole("link", { name: "Audit", exact: true }).click();
    await page
      .getByLabel("Reason", { exact: true })
      .fill("producer key provisioned");
    await page.getByRole("button", { name: "Apply filters" }).click();
    await expect(page.getByText("key created", { exact: true })).toBeVisible();
    await expect(page.getByText("key rotated", { exact: true })).toHaveCount(0);
    await page.getByText("key created", { exact: true }).click();
    await expect(page.getByText("Actor", { exact: true })).toBeVisible();
    const download = await page.request.get(
      "/api/v1/audit/export.csv?tenant_id=" +
        tenantId +
        "&reason=producer%20key%20provisioned",
    );
    expect(download.ok()).toBeTruthy();
    const csv = await download.text();
    expect(csv).toContain("key_created");
    expect(csv).not.toContain("key_rotated");
    const viewer = await browser.newContext();
    try {
      const v = await viewer.newPage();
      await signIn(v, "test-a-viewer");
      await v.getByLabel("Workspace").selectOption(tenantId);
      await v.goto("/audit");
      await expect(
        v.getByRole("heading", { name: "Access denied" }),
      ).toBeVisible();
      expect(
        (
          await v.request.get("/api/v1/audit/export.csv?tenant_id=" + tenantId)
        ).status(),
      ).toBe(403);
      expect(
        (await v.request.get("/api/v1/tenants/" + tenantId + "/keys")).status(),
      ).toBe(403);
    } finally {
      await viewer.close();
    }
  } finally {
    await execute(
      python,
      ["-m", "tools.ui_fixture", "cleanup-tenant", "--slug", slug],
      { cwd: root, timeout: 12000 },
    );
  }
});
