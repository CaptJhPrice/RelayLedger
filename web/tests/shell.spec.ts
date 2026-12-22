import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { signIn } from "./helpers";

test("landing theme keyboard and real API reference", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const captures = path.resolve(import.meta.dirname, "../../runs/captures");
  await mkdir(captures, { recursive: true });
  await page.screenshot({
    path: path.join(captures, "P10-landing.png"),
    fullPage: true,
  });
  await expect(
    page.getByRole("heading", { name: "Delivery you can account for." }),
  ).toBeVisible();
  const theme = page.getByRole("button", { name: "Switch to dark theme" });
  await theme.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page
    .getByRole("navigation", { name: "Public navigation" })
    .getByRole("link", { name: "API reference", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Endpoint inventory" }),
  ).toBeVisible();
  await expect(page.getByText("/api/v1/events", { exact: true })).toBeVisible();
});

test("real login, keyboard navigation, logout and protected route", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await signIn(page);
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(
    page.getByText("Accepted events", { exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("Workspace")).toHaveValue(/.+/);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login/);
  await page.goto("/overview");
  await expect(page).toHaveURL(/\/login/);
});
