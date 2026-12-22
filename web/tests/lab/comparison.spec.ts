import { expect, test } from "@playwright/test";
import { signIn } from "../helpers";
import { reviewLivePage } from "./review";

test("start bounded paired smoke, inspect actual reports and refuse wrong lanes", async ({
  page,
}) => {
  test.setTimeout(240000);
  await signIn(page, "lab-a-operator", "lab");
  await page.getByRole("link", { name: "Benchmarks", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Benchmarks", exact: true }),
  ).toBeVisible();
  await page.getByRole("combobox", { name: "Preset" }).selectOption("smoke");
  await page.getByRole("button", { name: "Start paired run" }).click();
  await expect(page).toHaveURL(/pair=/);
  const pairId = new URL(page.url()).searchParams.get("pair");
  if (!pairId) throw new Error("Missing paired evaluation identity");
  await expect(page.getByRole("link", { name: "Compare lanes" })).toBeVisible({
    timeout: 120000,
  });
  const me = await (await page.request.get("/api/v1/me")).json();
  const tenantId = me.memberships[0].tenant_id;
  const response = await page.request.get(
    "/api/v1/evaluation/pairs/" + pairId + "?tenant_id=" + tenantId,
  );
  expect(response.ok()).toBeTruthy();
  const detail = await response.json();
  expect(detail.report.verified).toBeTruthy();
  expect(detail.report.baseline.correctness.extra_effects).toBeGreaterThan(0);
  expect(detail.report.candidate.correctness.extra_effects).toBe(0);
  expect(detail.report.baseline.correctness.expected).toBe(90);
  expect(detail.report.candidate.correctness.expected).toBe(90);
  const jsonExport = await page.request.get(
    "/api/v1/evaluation/pairs/" + pairId + "/export.json?tenant_id=" + tenantId,
  );
  expect(await jsonExport.json()).toEqual(detail.report);
  const markdown = await page.request.get(
    "/api/v1/evaluation/pairs/" + pairId + "/export.md?tenant_id=" + tenantId,
  );
  expect(await markdown.text()).toContain(detail.report.workload_sha256);
  await reviewLivePage(page, "benchmark-completed");
  await page.getByRole("link", { name: "Compare lanes" }).click();
  await expect(
    page.getByRole("heading", { name: "Same lost reply, two receivers" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Measured comparison" }),
  ).toBeVisible();
  expect(detail.report.demo.baseline.effects).toBe(2);
  expect(detail.report.demo.candidate.effects).toBe(1);
  await page.setViewportSize({ width: 360, height: 900 });
  const comparisonTable = page.getByRole("region", {
    name: "Measured comparison table",
  });
  await comparisonTable.focus();
  await expect(comparisonTable).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect
    .poll(() => comparisonTable.evaluate((element) => element.scrollLeft))
    .toBeGreaterThan(0);
  await comparisonTable.evaluate((element) => (element.scrollLeft = 0));
  await reviewLivePage(page, "compare-completed");
  const wrong =
    "/compare?baseline=" +
    detail.report.candidate.run_id +
    "&candidate=" +
    detail.report.baseline.run_id;
  await page.goto(wrong);
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(
    page.getByText(
      "Choose the baseline and candidate from the same paired workload",
      { exact: true },
    ),
  ).toBeVisible();
});
