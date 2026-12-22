import { expect, test } from "@playwright/test";
import { signIn } from "../helpers";
test("owned recording exports and reset preserve prior run", async ({
  page,
}) => {
  test.setTimeout(125000);
  await signIn(page, "lab-a-operator", "lab");
  await page.getByRole("link", { name: "Lab", exact: true }).click();
  await page.getByRole("button", { name: "Start live run" }).click();
  await expect(page).toHaveURL(/run=/);
  const oldId = new URL(page.url()).searchParams.get("run");
  if (!oldId) throw new Error("Missing run identity");
  await expect(page.getByText("completed", { exact: true })).toBeVisible({
    timeout: 80000,
  });
  await page.getByRole("button", { name: "Recorded playback" }).click();
  await expect(
    page.getByRole("heading", { name: "Recorded synthetic run" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Next fact" }).click();
  await expect(page.getByText("2 / 11 facts", { exact: true })).toBeVisible();
  const me = await (await page.request.get("/api/v1/me")).json();
  const query = "?tenant_id=" + me.memberships[0].tenant_id;
  const prefix = "/api/v1/lab/runs/" + oldId;
  const recording = await (
    await page.request.get(prefix + "/recording" + query)
  ).json();
  const downloaded = await page.request.get(prefix + "/export.json" + query);
  expect(downloaded.ok()).toBeTruthy();
  expect(await downloaded.json()).toEqual(recording);
  const markdown = await page.request.get(prefix + "/export.md" + query);
  expect(markdown.ok()).toBeTruthy();
  expect(await markdown.text()).toContain(recording.sha256);
  expect(JSON.stringify(recording)).not.toContain(oldId);
  page.once("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: "Reset to new run" }).click();
  await expect(page).not.toHaveURL(new RegExp(oldId));
  const newId = new URL(page.url()).searchParams.get("run");
  expect(newId).not.toBe(oldId);
  await expect(page.getByText("completed", { exact: true })).toBeVisible({
    timeout: 80000,
  });
  expect(
    await (await page.request.get(prefix + "/recording" + query)).json(),
  ).toEqual(recording);
});
