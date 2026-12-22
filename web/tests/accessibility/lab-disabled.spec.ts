import { expect, test } from "@playwright/test";
import { signIn } from "../helpers";
test("normal test profile cannot expose live laboratory controls", async ({
  page,
}) => {
  await signIn(page);
  await page.getByRole("link", { name: "Lab", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Live lab disabled" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Start live run" }),
  ).toHaveCount(0);
  const me = await (await page.request.get("/api/v1/me")).json();
  expect(
    (
      await page.request.get(
        "/api/v1/lab/runs?tenant_id=" + me.memberships[0].tenant_id,
      )
    ).status(),
  ).toBe(403);
  await page.getByRole("link", { name: "Benchmarks", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Start paired run" }),
  ).toBeDisabled();
});
