export type RunState =
  | "QUEUED"
  | "RUNNING"
  | "VERIFYING"
  | "FINALIZING"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED"
  | "TIMED_OUT"
  | "BUDGET_EXCEEDED";

export type RunSummary = {
  id: string;
  state: RunState;
  target_url: string;
  created_at: string;
};

export type RunProgress = {
  run_id: string;
  state: RunState;
  agents: { role: string; state: string }[];
  journeys_count: number;
  candidates_count: number;
  confirmed_count: number;
  termination_reason: string | null;
};

function baseUrl(): string {
  return process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
}

function csrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)sentinel_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const token = csrfToken();
  if (token && init?.method && init.method !== "GET") {
    headers.set("x-csrf-token", token);
  }
  const response = await fetch(`${baseUrl()}${path}`, {
    credentials: "include",
    ...init,
    headers,
  });
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function listRuns(): Promise<RunSummary[]> {
  if (!baseUrl()) {
    // No API configured (static test environment): show the empty state, never fixture data.
    return [];
  }
  return request<RunSummary[]>("/runs");
}

export async function createRun(input: {
  target_url: string;
  objective: string;
  mode?: string;
}): Promise<RunSummary> {
  return request<RunSummary>("/runs", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(input),
  });
}

export async function cancelRun(runId: string): Promise<void> {
  await request(`/runs/${runId}/cancel`, { method: "POST" });
}

export async function getRunProgress(runId: string): Promise<RunProgress> {
  return request<RunProgress>(`/runs/${runId}/progress`);
}
