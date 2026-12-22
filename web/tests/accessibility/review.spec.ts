import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { randomUUID } from "node:crypto";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { signIn } from "../helpers";

const execute = promisify(execFile);
const root = path.resolve(import.meta.dirname, "../../..");
const python = path.join(
  root,
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python",
);
const captureDir = path.join(
  root,
  "runs",
  "captures",
  "review-" + new Date().toISOString().replaceAll(/[:.]/g, "-"),
);
type Finding = {
  route: string;
  width: number;
  theme: string;
  overflow: number;
  violations: {
    id: string;
    impact: string | null | undefined;
    targets: unknown[];
  }[];
};
async function fixture(eventId: string, outcome?: "dead" | "retry_wait") {
  const args = [
    "-m",
    "tools.ui_fixture",
    "submit",
    "--event-id",
    eventId,
    ...(outcome ? ["--outcome", outcome] : ["--deliver"]),
  ];
  return JSON.parse(
    (await execute(python, args, { cwd: root, timeout: 40000 })).stdout,
  ) as { event_ref: string; event_id: string };
}
async function inspect(
  page: Page,
  route: string,
  url: string,
  heading: string,
  width: number,
  theme: string,
): Promise<Finding> {
  await page.setViewportSize({ width, height: 900 });
  await page.goto(url);
  await expect(
    page.getByRole("heading", { name: heading, exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Loading data", { exact: true })).toHaveCount(0);
  await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
  const overflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth -
      document.documentElement.clientWidth,
  );
  await page.screenshot({
    path: path.join(captureDir, width + "-" + theme + "-" + route + ".png"),
    fullPage: true,
    animations: "disabled",
  });
  const report = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  return {
    route,
    width,
    theme,
    overflow,
    violations: report.violations.map((issue) => ({
      id: issue.id,
      impact: issue.impact,
      targets: issue.nodes.map((node) => node.target),
    })),
  };
}
test("review every implemented console route at three widths and both themes", async ({
  browser,
}) => {
  test.setTimeout(360000);
  await mkdir(captureDir, { recursive: true });
  const deliveredId = "ui-" + randomUUID().replaceAll("-", "").slice(0, 18);
  const deadId = "ui-" + randomUUID().replaceAll("-", "").slice(0, 18);
  const findings: Finding[] = [];
  try {
    const delivered = await fixture(deliveredId);
    await fixture(deadId, "dead");
    const routes = [
      ["overview", "/overview", "Overview"],
      ["events", "/events", "Events"],
      ["event-detail", "/events/" + delivered.event_ref, deliveredId],
      [
        "attempts",
        "/events/" + delivered.event_ref + "/attempts",
        "Delivery attempts",
      ],
      ["workers", "/workers", "Workers"],
      ["queues", "/queues", "Queues"],
      ["dead-letters", "/dead-letters", "Dead letters"],
      ["tenants", "/tenants", "Tenants"],
      ["audit", "/audit", "Audit"],
      ["api-docs", "/api-docs", "API reference"],
      ["settings", "/settings", "Settings"],
      ["lab", "/lab", "Lab"],
      ["benchmarks", "/benchmarks", "Benchmarks"],
      ["compare", "/compare", "Compare"],
    ];
    for (const theme of ["light", "dark"]) {
      for (const width of [360, 768, 1440]) {
        const context = await browser.newContext({
          colorScheme: theme as "light" | "dark",
          reducedMotion: "reduce",
        });
        try {
          const page = await context.newPage();
          findings.push(
            await inspect(
              page,
              "landing",
              "/",
              "Delivery you can account for.",
              width,
              theme,
            ),
            await inspect(page, "login", "/login", "Sign in", width, theme),
          );
          await signIn(page);
          for (const [route, url, heading] of routes) {
            findings.push(
              await inspect(page, route, url, heading, width, theme),
            );
          }
          if (width === 360) {
            await page.goto("/overview");
            await expect(
              page.getByRole("heading", { name: "Overview", exact: true }),
            ).toBeVisible();
            await page.keyboard.press("Tab");
            await expect(
              page.getByRole("link", { name: "Skip to content" }),
            ).toBeFocused();
            await page.keyboard.press("Enter");
            const menu = page.getByRole("button", {
              name: "Toggle navigation",
            });
            await menu.focus();
            await page.keyboard.press("Enter");
            const events = page.getByRole("link", {
              name: "Events",
              exact: true,
            });
            await events.focus();
            await page.keyboard.press("Enter");
            await expect(
              page.getByRole("heading", { name: "Events" }),
            ).toBeVisible();
            await expect(menu).toHaveAttribute("aria-expanded", "false");
          }
        } finally {
          await context.close();
        }
      }
    }
    expect(findings).toHaveLength(96);
    const defects = findings.filter(
      (item) => item.overflow > 1 || item.violations.length,
    );
    expect(
      defects.map((item) => ({
        route: item.route,
        width: item.width,
        theme: item.theme,
        overflow: item.overflow,
        ids: item.violations.map((v) => v.id),
      })),
    ).toEqual([]);
  } finally {
    console.log("Responsive review evidence: " + captureDir);
    await writeFile(
      path.join(captureDir, "findings.json"),
      JSON.stringify(findings, null, 2),
    );
    for (const eventId of [deliveredId, deadId])
      await execute(
        python,
        ["-m", "tools.ui_fixture", "cleanup", "--event-id", eventId],
        { cwd: root, timeout: 10000 },
      );
  }
});
