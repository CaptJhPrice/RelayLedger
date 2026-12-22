import { expect, test } from "@playwright/test";
import { signIn } from "../helpers";

// The managed stack serves compiled, versioned assets from its actual API origin.
test("native packaged console logs in and survives direct navigation", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Delivery you can account for." }),
  ).toBeVisible();
  await signIn(page, "release-a-admin", "release");
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Accepted events", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Events", exact: true }).click();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Events", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login/);
  expect(
    (await page.request.get("/api/v1/unknown-release-route")).status(),
  ).toBe(404);
  expect(errors).toEqual([]);
});
