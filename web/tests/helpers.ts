import { expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import path from "node:path";

export async function signIn(
  page: Page,
  account = "test-a-admin",
  profile = "test",
) {
  const passwords = JSON.parse(
    await readFile(
      path.resolve(
        import.meta.dirname,
        "../../.private/profiles/" + profile + ".console.json",
      ),
      "utf8",
    ),
  ) as Record<string, string>;
  await page.goto("/login");
  await page.getByLabel("Login").fill(account);
  await page.getByLabel("Password").fill(passwords[account]);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/overview/);
}
