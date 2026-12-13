import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 60000,
  use: {
    baseURL: "http://localhost:3000",
  },
  webServer: {
    command: "npx --no-install next start -p 3000",
    url: "http://localhost:3000/runs",
    reuseExistingServer: true,
    timeout: 120000,
  },
});
