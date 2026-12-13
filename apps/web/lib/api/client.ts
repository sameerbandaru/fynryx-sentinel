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

const FIXTURE_RUNS: RunSummary[] = [
  {
    id: "r1",
    state: "COMPLETED",
    target_url: "http://demo-booking/search",
    created_at: "2026-12-13T09:00:00Z",
  },
];

export async function listRuns(): Promise<RunSummary[]> {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (!base) {
    return FIXTURE_RUNS;
  }
  const response = await fetch(`${base}/runs`, { credentials: "include" });
  if (!response.ok) {
    throw new Error(`Failed to load runs: ${response.status}`);
  }
  return (await response.json()) as RunSummary[];
}
