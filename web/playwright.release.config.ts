import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

const port = Number(process.env.RL_RELEASE_PORT ?? 8800);
if (!Number.isInteger(port) || port < 1024 || port > 65535)
  throw new Error("Invalid loopback release port");

export default defineConfig({
  ...base,
  testIgnore: [],
  testMatch: "**/install/*.spec.ts",
  webServer: undefined,
  use: { ...base.use, baseURL: `http://127.0.0.1:${port}` },
});
