import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  use: {
    baseURL: "http://127.0.0.1:8000",
    viewport: { width: 1366, height: 768 },
    headless: true,
  },
});
