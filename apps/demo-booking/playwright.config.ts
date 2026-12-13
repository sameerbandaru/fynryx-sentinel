import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 30000,
  use: {
    baseURL: "http://localhost:3001",
  },
  webServer: {
    command: "npx --no-install next dev -p 3001",
    url: "http://localhost:3001/search",
    reuseExistingServer: true,
    timeout: 120000,
    env: { DEMO_MODE: "clean" },
  },
});
