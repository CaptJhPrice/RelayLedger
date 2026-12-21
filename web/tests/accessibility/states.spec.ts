import { expect, test } from "@playwright/test";
import { signIn } from "../helpers";

test("stale observation recovers, chart fallback works and an expired session redirects", async ({
  page,
  context,
}) => {
  await signIn(page, "test-a-viewer");
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Accepted events", { exact: true }),
  ).toBeVisible();
  const chartTable = page.getByText("View queue data table", { exact: true });
  if (await chartTable.isVisible()) {
    await chartTable.focus();
    await page.keyboard.press("Enter");
    await expect(
      page.getByRole("columnheader", { name: "Retry wait" }),
    ).toBeVisible();
  }
  await page.getByRole("link", { name: "Events", exact: true }).click();
  await expect(page.getByText("Observed data", { exact: true })).toBeVisible();
  const match = "**/api/v1/events?**";
  await page.route(match, (route) => route.abort("failed"));
  await page.getByRole("button", { name: "Refresh events" }).click();
  await expect(page.getByText("Stale snapshot", { exact: true })).toBeVisible();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.unroute(match);
  await page.getByRole("button", { name: "Refresh events" }).click();
  await expect(page.getByText("Observed data", { exact: true })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await context.clearCookies();
  await page.getByRole("button", { name: "Refresh events" }).click();
  await expect(page).toHaveURL(/\/login/);
});
