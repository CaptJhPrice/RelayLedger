import { expect, test, type Page } from "@playwright/test";
import { performance } from "node:perf_hooks";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { signIn } from "../helpers";

type Rehearsal = {
  name: string;
  budget_seconds: number;
  elapsed_seconds: number;
  run_id: string;
  reservations: number;
  claims: number;
};
async function runScenario(page: Page, scenario: string) {
  await page.goto("/lab");
  await page.getByRole("combobox", { name: "Scenario" }).selectOption(scenario);
  await page.getByRole("button", { name: "Start live run" }).click();
  await expect(page).toHaveURL(/run=/);
  const runId = new URL(page.url()).searchParams.get("run");
  if (!runId) throw new Error("Missing owned run");
  await expect(page.getByText("completed", { exact: true })).toBeVisible({
    timeout: 80000,
  });
  const me = await (await page.request.get("/api/v1/me")).json();
  const response = await page.request.get(
    "/api/v1/lab/runs/" + runId + "?tenant_id=" + me.memberships[0].tenant_id,
  );
  expect(response.ok()).toBeTruthy();
  const result = await response.json();
  expect(result.reservations).toBe(1);
  expect(result.delivered).toBe(1);
  return { runId, result };
}
test("timed live rehearsal with lost ACK, quarantined replay and stale fence", async ({
  page,
}) => {
  test.setTimeout(240000);
  const evidence: Rehearsal[] = [];
  const folder = path.resolve(
    import.meta.dirname,
    "../../../runs/demonstrations",
  );
  await mkdir(folder, { recursive: true });
  try {
    let start = performance.now();
    await signIn(page, "lab-a-operator", "lab");
    const flagship = await runScenario(page, "lost_ack");
    await expect(
      page.getByRole("article", { name: "Committed reply dropped" }),
    ).toBeVisible();
    await expect(
      page.getByRole("article", { name: "Original receipt returned" }),
    ).toBeVisible();
    expect(flagship.result.facts).toHaveLength(11);
    evidence.push({
      name: "2-minute live sender and receiver",
      budget_seconds: 120,
      elapsed_seconds: (performance.now() - start) / 1000,
      run_id: flagship.runId,
      reservations: flagship.result.reservations,
      claims: flagship.result.attempts,
    });

    start = performance.now();
    const replay = await runScenario(page, "replay_race");
    await expect(
      page.getByRole("article", { name: "Replay committed" }),
    ).toBeVisible();
    expect(replay.result.attempts).toBe(6);
    const externalId = "lab-" + replay.runId.replaceAll("-", "");
    await page.getByRole("link", { name: "Events", exact: true }).click();
    await page
      .getByRole("textbox", { name: "Search event ID" })
      .fill(externalId);
    await page.getByRole("button", { name: "Apply search" }).click();
    await page.getByRole("link", { name: externalId, exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Receiver evidence" }),
    ).toBeVisible();
    await page.getByRole("link", { name: "Inspect attempts" }).click();
    await expect(
      page.getByRole("heading", { name: "Delivery attempts" }),
    ).toBeVisible();
    await expect(page.getByText("Generation 6", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Dead letters", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Dead letters", exact: true }),
    ).toBeVisible();
    await page.getByRole("link", { name: "Overview", exact: true }).click();
    await expect(
      page.getByText("Delivery success", { exact: true }),
    ).toBeVisible();
    evidence.push({
      name: "5-minute quarantine and recovery",
      budget_seconds: 300,
      elapsed_seconds: (performance.now() - start) / 1000,
      run_id: replay.runId,
      reservations: replay.result.reservations,
      claims: replay.result.attempts,
    });

    start = performance.now();
    const stale = await runScenario(page, "lease_expiry");
    await expect(
      page.getByRole("article", { name: "Stale ack rejected" }),
    ).toBeVisible();
    expect(stale.result.attempts).toBe(2);
    await page.getByRole("link", { name: "Workers", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Workers", exact: true }),
    ).toBeVisible();
    evidence.push({
      name: "15-minute fencing and architecture",
      budget_seconds: 900,
      elapsed_seconds: (performance.now() - start) / 1000,
      run_id: stale.runId,
      reservations: stale.result.reservations,
      claims: stale.result.attempts,
    });
    expect(
      evidence.every((row) => row.elapsed_seconds <= row.budget_seconds),
    ).toBeTruthy();
  } finally {
    await writeFile(
      path.join(folder, "live-rehearsal.json"),
      JSON.stringify(evidence, null, 2),
    );
  }
});
