/* AUTO-GENERATED from packages/contracts/schemas/contracts.json. Do not edit. */

export interface Contracts {}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "ElementLocator".
 */
export interface ElementLocator {
  strategy: "role_name" | "test_id" | "css_fingerprint";
  role?: string;
  name?: string;
  test_id?: string;
  css?: string;
  fingerprint?: string;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "ObservableAssertion".
 */
export interface ObservableAssertion {
  kind:
    "TEXT_CONTAINS" | "NUMERIC_EQUALS" | "ELEMENT_PRESENT" | "ELEMENT_ABSENT" | "URL_PATH_EQUALS" | "HTTP_STATUS" | "CONSOLE_ERROR" | "RESPONSE_BODY_CONTAINS";
  target: string;
  expected: string;
  actual?: string | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "ActionStep".
 */
export interface ActionStep {
  tool: string;
  params: {
    [k: string]: unknown;
  };
  locator: ElementLocator;
  preconditions: {
    [k: string]: unknown;
  };
  state_ref?: string | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "JourneyTrace".
 */
export interface JourneyTrace {
  steps: ActionStep[];
  routes: string[];
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "FindingCandidate".
 */
export interface FindingCandidate {
  category: string;
  title: string;
  expected: string;
  actual: string;
  assertion: ObservableAssertion;
  trace: ActionStep[];
  routes?: string[];
  failure_signature?: string;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Finding".
 */
export interface Finding {
  id: string;
  run_id: string;
  fingerprint: string;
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
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "RunPolicySnapshot".
 */
export interface RunPolicySnapshot {
  authorized_domains: string[];
  mode: string;
  budget: {
    [k: string]: unknown;
  };
  redaction_policy_version: string;
  policy_epoch: number;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "InferenceUsage".
 */
export interface InferenceUsage {
  input_tokens: number;
  output_tokens: number;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "InferenceRequest".
 */
export interface InferenceRequest {
  messages: {
    [k: string]: unknown;
  }[];
  model: string;
  tools?: {
    [k: string]: unknown;
  }[];
  max_output_tokens?: number;
  response_format?: {
    [k: string]: unknown;
  } | null;
  images?: string[];
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "InferenceResponse".
 */
export interface InferenceResponse {
  content: string;
  tool_calls?: {
    [k: string]: unknown;
  }[];
  usage: InferenceUsage;
  finish_reason?: string | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "ProviderCapabilities".
 */
export interface ProviderCapabilities {
  tool_calling: boolean;
  structured_output: boolean;
  vision: boolean;
  max_context: number;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "BudgetReservation".
 */
export interface BudgetReservation {
  id: string;
  run_id: string;
  kind: string;
  state: string;
  estimated: number;
  actual?: number | null;
  expires_at?: string | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "VerificationAttempt".
 */
export interface VerificationAttempt {
  id: string;
  finding_id: string;
  attempt_no: number;
  outcome: string;
  assertion_results: {
    [k: string]: unknown;
  };
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "RunReport".
 */
export interface RunReport {
  id: string;
  run_id: string;
  version: number;
  status: string;
  snapshot: {
    [k: string]: unknown;
  };
  generated_at?: string | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "AgentAction".
 */
export interface AgentAction {
  tool: string;
  params: {
    [k: string]: unknown;
  };
  assertion?: ObservableAssertion | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Session".
 */
export interface Session {
  id: string;
  user_id: string;
  token_hash: string;
  csrf_secret_hash?: string | null;
  created_at?: string | null;
  last_seen_at?: string | null;
  expires_at: string;
  revoked_at?: string | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "AuthorizationTarget".
 */
export interface AuthorizationTarget {
  id: string;
  project_id: string;
  url_pattern: string;
  mode: string;
  approved_by?: string | null;
  approved_at?: string | null;
  expires_at?: string | null;
  revoked_at?: string | null;
  revoked_by?: string | null;
  active: boolean;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "DailySpend".
 */
export interface DailySpend {
  spend_date: string;
  spent_units: number;
  reserved_units: number;
  limit_units: number;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "AgentEvent".
 */
export interface AgentEvent {
  run_id: string;
  seq: number;
  kind: "RUN_STATE" | "AGENT_ACTION" | "JOURNEY" | "CANDIDATE" | "VERIFICATION" | "ARTIFACT" | "TERMINATION";
  payload: {
    [k: string]: unknown;
  };
  at: string;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "RunJob".
 */
export interface RunJob {
  run_id: string;
  role: "EXPLORER" | "FUNCTIONAL" | "VERIFIER";
  attempt_id: string;
  kind: string;
  payload: {
    [k: string]: unknown;
  };
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "ArtifactUpload".
 */
export interface ArtifactUpload {
  run_id: string;
  kind: string;
  content_type: string;
  storage_key: string;
  sha256: string;
  size: number;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "RunProgress".
 */
export interface RunProgress {
  run_id: string;
  state: string;
  agents: {
    [k: string]: unknown;
  }[];
  journeys_count: number;
  candidates_count: number;
  confirmed_count: number;
  termination_reason: string | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "VerificationJob".
 */
export interface VerificationJob {
  run_id: string;
  finding_id: string;
  attempt_limit?: number;
}
