import { defineConfig } from "@playwright/test";
import path from "node:path";
import base from "./playwright.config";

export default defineConfig({
  ...base,
  testIgnore: [],
  testMatch: "**/lab/*.spec.ts",
  webServer: [
    {
      command:
        process.platform === "win32"
          ? ".\\.venv\\Scripts\\python.exe -m tools.server --profile lab --lab"
          : ".venv/bin/python -m tools.server --profile lab --lab",
      cwd: path.resolve(import.meta.dirname, ".."),
      url: "http://127.0.0.1:8000/health/ready",
      timeout: 40000,
      reuseExistingServer: false,
    },
    {
      command: process.platform === "win32" ? "npm.cmd run dev" : "npm run dev",
      cwd: import.meta.dirname,
      url: "http://127.0.0.1:5173",
      timeout: 40000,
      reuseExistingServer: false,
    },
  ],
});
