import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

export default defineConfig({
  testDir: "./tests",
  testIgnore: ["**/lab/**", "**/replay/**", "**/install/**"],
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "off",
    video: "off",
    screenshot: "off",
    ...devices["Desktop Chrome"],
  },
  webServer: [
    {
      command:
        process.platform === "win32"
          ? ".\\.venv\\Scripts\\python.exe -m tools.server --profile test"
          : ".venv/bin/python -m tools.server --profile test",
      cwd: path.resolve(import.meta.dirname, ".."),
      url: "http://127.0.0.1:8000/health/ready",
      timeout: 40_000,
      reuseExistingServer: false,
    },
    {
      command: process.platform === "win32" ? "npm.cmd run dev" : "npm run dev",
      cwd: import.meta.dirname,
      url: "http://127.0.0.1:5173",
      timeout: 40_000,
      reuseExistingServer: false,
    },
  ],
});
