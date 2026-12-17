import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/defective",
  timeout: 30000,
  use: {
    baseURL: "http://localhost:3002",
  },
  webServer: {
    command: "npx --no-install next dev -p 3002",
    url: "http://localhost:3002/search",
    reuseExistingServer: true,
    timeout: 120000,
    env: { NEXT_PUBLIC_DEMO_MODE: "defective" },
  },
});
