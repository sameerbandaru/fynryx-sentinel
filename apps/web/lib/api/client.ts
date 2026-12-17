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

export type EvidenceItem = {
  role: string;
  artifact_id: string;
  kind: string;
  content_type: string;
  redaction_status: "CLEAN" | "REDACTED" | "WITHHELD";
  expires_at: string | null;
};

export type VerificationAttempt = {
  attempt_no: number;
  outcome: string;
  assertion_results: Record<string, unknown>;
  finished_at: string | null;
};

export type FindingSummary = {
  id: string;
  run_id: string;
  category: string;
  title: string;
  severity: string;
  confidence: number;
  verification_status: string;
  evidence_completeness: string;
  release_eligible: boolean;
  expected: string;
  actual: string;
  routes: string[];
  elements: string[];
  failure_signature: string;
};

export type FindingDetail = FindingSummary & {
  evidence: EvidenceItem[];
  verification_attempts: VerificationAttempt[];
};

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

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
    let detail = `Request failed: ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Non-JSON error body: keep the status message.
    }
    throw new ApiError(detail, response.status);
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

export async function getRun(runId: string): Promise<RunSummary> {
  return request<RunSummary>(`/runs/${runId}`);
}

export async function cancelRun(runId: string): Promise<void> {
  await request(`/runs/${runId}/cancel`, { method: "POST" });
}

export async function getRunProgress(runId: string): Promise<RunProgress> {
  return request<RunProgress>(`/runs/${runId}/progress`);
}

export async function getRunFindings(runId: string): Promise<FindingSummary[]> {
  return request<FindingSummary[]>(`/runs/${runId}/findings`);
}

export async function getFinding(findingId: string): Promise<FindingDetail> {
  return request<FindingDetail>(`/findings/${findingId}`);
}

export async function getArtifactUrl(
  artifactId: string
): Promise<{ url: string; expires_at: string }> {
  return request<{ url: string; expires_at: string }>(
    `/artifacts/${artifactId}/url`
  );
}

export async function getRunReport(
  runId: string
): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>(`/runs/${runId}/report`);
}
