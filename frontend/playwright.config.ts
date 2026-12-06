import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./src/test/e2e",
  timeout: 60_000,
  retries: 0,
  use: {
    baseURL: process.env.MEDFLOW_E2E_URL ?? "http://127.0.0.1:8000",
    headless: true,
    viewport: { width: 1280, height: 800 },
  },
});
