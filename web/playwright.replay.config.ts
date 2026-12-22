import { defineConfig } from "@playwright/test";
import base from "./playwright.config";
export default defineConfig({
  ...base,
  testIgnore: [],
  testMatch: "**/replay/*.spec.ts",
  use: { ...base.use, baseURL: "http://127.0.0.1:5174" },
  webServer: {
    command:
      process.platform === "win32"
        ? "npm.cmd run preview -- --port 5174 --strictPort"
        : "npm run preview -- --port 5174 --strictPort",
    cwd: import.meta.dirname,
    url: "http://127.0.0.1:5174/replay.html",
    timeout: 30000,
    reuseExistingServer: false,
  },
});
