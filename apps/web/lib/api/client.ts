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
  objective?: string | null;
  created_at: string;
};

export type JourneyProgress = {
  id: string;
  discovered_by: string | null;
  status: string;
  routes: string[];
  step_count: number;
};

export type RunProgress = {
  run_id: string;
  state: RunState;
  target_url?: string;
  objective?: string;
  mode?: string | null;
  created_at?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  budget?: {
    limit_units: number;
    spent_units: number;
    reserved_units: number;
  };
  agents: {
    role: string;
    state: string;
    heartbeat_at?: string | null;
    usage?: Record<string, number>;
  }[];
  journeys?: JourneyProgress[];
  journeys_count: number;
  candidates_count: number;
  confirmed_count: number;
  termination_reason: string | null;
};

export type Target = {
  id: string;
  project_id: string;
  url_pattern: string;
  mode: string;
  approved_by: string | null;
  approved_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  revoked_by: string | null;
  active: boolean;
  valid: boolean;
  status: "ACTIVE" | "EXPIRED" | "REVOKED" | "INACTIVE";
};

export type RuleCase = {
  case_id: string;
  quantity: string;
  expected: string;
  quantity_control: string;
  result_target: string;
  route: string;
  promotion_condition: string;
};

export type ApprovedRule = {
  id: string;
  kind: string;
  version?: string;
  source?: string;
  target_url?: string;
  route?: string;
  quantity_control?: string;
  result_target?: string;
  unit_fare?: string;
  precision?: number;
  promotion_condition?: string;
  options?: string[];
  max_cases?: number;
  cases?: RuleCase[];
  case_error?: string;
};

export type ComparisonAttempt = {
  status: string;
  measurement?: {
    outcome?: string;
    kind?: string;
    target?: string;
    expected?: string;
    actual?: string | null;
    reason?: string | null;
  } | null;
  error?: string | null;
};

export type ComparisonCase = {
  case_id: string;
  quantity?: string;
  expected?: string;
  test_sha256?: string;
  evidence_ids?: string[];
  attempts?: {
    candidate?: ComparisonAttempt[];
    reference?: ComparisonAttempt[];
  };
};

export type ComparisonPayload = {
  version: number;
  rule: ApprovedRule;
  candidate_build: { id: string; target_url: string };
  reference_build: { id: string; target_url: string };
  environment: Record<string, unknown>;
  required_case_ids: string[];
  cases: ComparisonCase[];
  decision?: string;
  parent_comparison_id?: string | null;
};

export type ComparisonRecord = {
  id: string;
  run_id: string;
  original_report_id: string | null;
  parent_comparison_id: string | null;
  version: number;
  decision: string;
  payload: ComparisonPayload;
  created_at: string;
};

export type SettingsResponse = {
  budgets: {
    run_limit_units: number;
    daily_limit_units: number;
    max_concurrent_runs: number;
    max_agents_per_run: number;
    max_actions_per_agent: number;
    max_pages_per_agent: number;
    max_run_seconds: number;
    verification_reserve_pct: number;
    max_recovery_attempts: number;
  };
  retention_days: {
    artifacts: number;
    runs: number;
    benchmarks: number;
  };
  inference: {
    base_url: string;
    models: Record<string, string>;
    provider_configured: boolean;
  };
  redaction_policy_version: string;
};

export type EvidenceItem = {
  role: string;
  artifact_id: string;
  kind: string;
  content_type: string;
  redaction_status: "CLEAN" | "REDACTED" | "WITHHELD";
  expires_at: string | null;
  sha256?: string;
  size?: number;
  policy_version?: string;
};

export type ObservableAssertion = {
  kind: string;
  target: string;
  expected: string;
  actual?: string | null;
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
  assertion?: ObservableAssertion | null;
  expectation_status?: string;
  expectation_source?: Record<string, unknown> | null;
  verification_reason?: string | null;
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
    if (
      response.status === 401 &&
      !path.startsWith("/auth/") &&
      typeof window !== "undefined" &&
      window.location.pathname !== "/login"
    ) {
      window.location.assign("/login");
    }
    throw new ApiError(detail, response.status);
  }
  return (await response.json()) as T;
}

export async function login(
  email: string,
  password: string
): Promise<{ ok: boolean; csrf_token: string }> {
  return request<{ ok: boolean; csrf_token: string }>("/auth/login", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export async function logout(): Promise<void> {
  await request("/auth/logout", { method: "POST" });
}

export async function verifySession(): Promise<{ user_id: string }> {
  return request<{ user_id: string }>("/auth/verify");
}

export async function listTargets(): Promise<Target[]> {
  return request<Target[]>("/targets");
}

export async function getSettings(): Promise<SettingsResponse> {
  return request<SettingsResponse>("/settings");
}

export async function listApprovedRules(runId: string): Promise<ApprovedRule[]> {
  return request<ApprovedRule[]>(`/runs/${runId}/approved-rules`);
}

export async function listComparisons(runId: string): Promise<ComparisonRecord[]> {
  return request<ComparisonRecord[]>(`/runs/${runId}/comparisons`);
}

export async function startFixComparison(
  findingId: string,
  input: {
    rule_id: string;
    candidate_target_id: string;
    reference_target_id: string;
  }
): Promise<ComparisonRecord> {
  return request<ComparisonRecord>(`/findings/${findingId}/fix-comparisons`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(input),
  });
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
  budget?: { limit_units: number };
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

export async function getRunFindings(
  runId: string,
  verificationStatus?: string
): Promise<FindingSummary[]> {
  const query = verificationStatus
    ? `?verification_status=${encodeURIComponent(verificationStatus)}`
    : "";
  return request<FindingSummary[]>(`/runs/${runId}/findings${query}`);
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
