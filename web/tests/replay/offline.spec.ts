import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import path from "node:path";

test("offline immutable recording preserves order, pause and digest integrity", async ({
  page,
  context,
}) => {
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  await page.goto("/replay.html");
  await expect(
    page.getByRole("heading", { name: "Recorded synthetic run" }),
  ).toBeVisible();
  await expect(page.getByText("1 / 11 facts", { exact: true })).toBeVisible();
  await context.setOffline(true);
  await page.getByRole("button", { name: "View paired evidence" }).click();
  await expect(
    page.getByRole("heading", { name: "Same lost reply, two receivers" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Next fact" }).click();
  await expect(page.getByText("2 / 11 facts", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Resume playback" }).click();
  await page.getByRole("button", { name: "Pause playback" }).click();
  await page.waitForTimeout(500);
  await expect(page.getByText("2 / 11 facts", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Next fact" }).click();
  await expect(page.getByText("3 / 11 facts", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Previous fact" }).click();
  await expect(page.getByText("2 / 11 facts", { exact: true })).toBeVisible();
  for (let step = 0; step < 4; step++)
    await page.getByRole("button", { name: "Next fact" }).click();
  await expect(page.getByText("6 / 11 facts", { exact: true })).toBeVisible();
  await expect(page.getByText("Unknown", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("article", { name: "Booking committed" }),
  ).toBeVisible();
  await page.getByLabel("Speed").selectOption("4");
  await page.getByRole("button", { name: "Resume playback" }).click();
  await expect(page.getByText("11 / 11 facts", { exact: true })).toBeVisible({
    timeout: 12000,
  });
  await expect(
    page.getByRole("article", { name: "Independent reconciliation" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Restart playback" }).click();
  await expect(page.getByText("1 / 11 facts", { exact: true })).toBeVisible();
  const file = path.resolve(
    import.meta.dirname,
    "../../src/features/replay/flagship.recording.json",
  );
  const data = JSON.parse(await readFile(file, "utf8"));
  data.recording.reservations = 999;
  await page.getByLabel("Open a local recording JSON").setInputFiles({
    name: "tampered.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(data)),
  });
  await expect(
    page.getByText("Recording digest mismatch", { exact: true }),
  ).toBeVisible();
  expect(
    requests.filter((value) => {
      const url = new URL(value);
      return url.hostname !== "127.0.0.1" || url.pathname.startsWith("/api/");
    }),
  ).toEqual([]);
});
