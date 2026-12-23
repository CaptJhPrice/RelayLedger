import { defineConfig } from "@playwright/test";
import path from "node:path";
import replay from "./playwright.replay.config";

export default defineConfig({
  ...replay,
  webServer: {
    command:
      process.platform === "win32"
        ? ".\\.venv\\Scripts\\python.exe -m tools.export_replay serve"
        : ".venv/bin/python -m tools.export_replay serve",
    cwd: path.resolve(import.meta.dirname, ".."),
    url: "http://127.0.0.1:5174/replay.html",
    timeout: 30000,
    reuseExistingServer: false,
  },
});
