import path from "node:path";
import { defineConfig } from "@playwright/test";

const REPO_ROOT = path.resolve(__dirname, "../..");
const REPO_PYTHONPATH = [
  path.join(REPO_ROOT, "services/api"),
  path.join(REPO_ROOT, "services/orchestrator"),
  path.join(REPO_ROOT, "packages/contracts/python"),
  path.join(REPO_ROOT, "packages/runtime"),
].join(path.delimiter);

const API_ENV = {
  ...process.env,
  PYTHONPATH: process.env.PYTHONPATH
    ? `${REPO_PYTHONPATH}${path.delimiter}${process.env.PYTHONPATH}`
    : REPO_PYTHONPATH,
  DATABASE_URL:
    process.env.DATABASE_URL ??
    "postgresql+psycopg://postgres:postgres@localhost:55432/sentinel_test",
  REDIS_URL: process.env.REDIS_URL ?? "redis://localhost:6379/0",
  MINIO_ENDPOINT: process.env.MINIO_ENDPOINT ?? "localhost:9000",
  MINIO_ACCESS_KEY: process.env.MINIO_ACCESS_KEY ?? "minio",
  MINIO_SECRET_KEY: process.env.MINIO_SECRET_KEY ?? "minio123",
  ARTIFACT_BASE_URL: "http://localhost:3000/api",
  ARTIFACT_SIGNING_SECRET: process.env.ARTIFACT_SIGNING_SECRET ?? "web-e2e-signing",
  VERIFIER_TOKEN: process.env.VERIFIER_TOKEN ?? "test-token",
};

export default defineConfig({
  testDir: "./tests",
  timeout: 90000,
  use: {
    baseURL: "http://localhost:3000",
    storageState: path.join(__dirname, ".playwright/state.json"),
  },
  webServer: [
    {
      command:
        "python scripts/seed_web_e2e.py && python -m uvicorn main:app --host 127.0.0.1 --port 8000 --app-dir services/api",
      cwd: REPO_ROOT,
      url: "http://127.0.0.1:8000/health",
      reuseExistingServer: false,
      timeout: 120000,
      env: API_ENV,
    },
    {
      command: "npx --no-install next dev -p 3000",
      cwd: __dirname,
      url: "http://localhost:3000/runs",
      reuseExistingServer: false,
      timeout: 120000,
      env: {
        ...process.env,
        NEXT_PUBLIC_API_BASE_URL: "/api",
        API_ORIGIN: "http://localhost:8000",
      },
    },
  ],
});
