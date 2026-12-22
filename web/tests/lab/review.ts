import { expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { mkdir } from "node:fs/promises";
import path from "node:path";

export async function reviewLivePage(page: Page, route: string) {
  const captures = path.resolve(
    import.meta.dirname,
    "../../../runs/captures/" +
      route +
      "-" +
      new Date().toISOString().replaceAll(/[:.]/g, "-"),
  );
  await mkdir(captures, { recursive: true });
  console.log("Populated review evidence: " + captures);
  for (const theme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    for (const width of [360, 768, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({
        path: path.join(captures, `${width}-${theme}-${route}.png`),
        fullPage: true,
        animations: "disabled",
      });
      expect(
        await page.evaluate(
          () =>
            document.documentElement.scrollWidth -
            document.documentElement.clientWidth,
        ),
        `${route} ${width} ${theme} overflow`,
      ).toBeLessThanOrEqual(1);
      const report = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();
      expect(
        report.violations.map(({ id, nodes }) => ({
          id,
          targets: nodes.map((node) => node.target),
        })),
        `${route} ${width} ${theme}`,
      ).toEqual([]);
    }
  }
}
