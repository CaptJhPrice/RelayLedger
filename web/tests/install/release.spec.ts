import { expect, test } from "@playwright/test";
import { signIn } from "../helpers";

// The managed stack serves compiled, versioned assets from its actual API origin.
test("native packaged console logs in and survives direct navigation", async ({
  page,
  context,
}) => {
  const profile = process.env.RL_RELEASE_PROFILE ?? "release";
  if (profile !== "release" && profile !== "demo")
    throw new Error("Invalid install profile");
  const external: string[] = [];
  await context.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (
      ["http:", "https:"].includes(url.protocol) &&
      url.hostname !== "127.0.0.1"
    ) {
      external.push(url.origin);
      await route.abort();
    } else {
      await route.continue();
    }
  });
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Delivery you can account for." }),
  ).toBeVisible();
  await signIn(page, profile + "-a-admin", profile);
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
  await page.goto("/replay.html");
  await expect(
    page.getByRole("heading", { name: "Recorded synthetic run" }),
  ).toBeVisible();
  await context.setOffline(true);
  await page.getByRole("button", { name: "Next fact" }).click();
  await expect(page.getByText("2 / 11 facts", { exact: true })).toBeVisible();
  expect(external).toEqual([]);
  expect(errors).toEqual([]);
});
