"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { RunState } from "../../../components/run-state";
import {
  cancelRun,
  getRunFindings,
  getRunProgress,
  type FindingSummary,
  type RunProgress,
} from "../../../lib/api/client";

const ACTIVE = new Set(["QUEUED", "RUNNING", "VERIFYING", "FINALIZING"]);
const PARTIAL = new Set(["CANCELLED", "TIMED_OUT", "BUDGET_EXCEEDED", "FAILED"]);
const TERMINAL = new Set([
  "COMPLETED",
  "FAILED",
  "CANCELLED",
  "TIMED_OUT",
  "BUDGET_EXCEEDED",
]);
const FILTERS = [
  "ALL",
  "CONFIRMED",
  "INTERMITTENT",
  "UNVERIFIED",
  "INCONCLUSIVE",
] as const;

type Filter = (typeof FILTERS)[number];

function findingLabel(finding: FindingSummary): string {
  if (finding.expectation_status === "REJECTED") {
    return "Expectation rejected";
  }
  if (finding.verification_status === "CONFIRMED") {
    if (finding.release_eligible) return "Fully confirmed";
    if (finding.evidence_completeness !== "COMPLETE") {
      return "Confirmed — evidence incomplete";
    }
    return "Confirmed — expectation unreviewed";
  }
  return finding.verification_status;
}

function findingTone(finding: FindingSummary): string {
  if (finding.verification_status === "CONFIRMED" && finding.release_eligible) {
    return "verified";
  }
  return "suspected";
}

export default function RunDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [progress, setProgress] = useState<RunProgress | null>(null);
  const [findings, setFindings] = useState<FindingSummary[]>([]);
  const [filter, setFilter] = useState<Filter>("ALL");
  const [error, setError] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);

  const load = useCallback(async () => {
    try {
      const [nextProgress, nextFindings] = await Promise.all([
        getRunProgress(id),
        getRunFindings(id),
      ]);
      setProgress(nextProgress);
      setFindings(nextFindings);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!progress || !ACTIVE.has(progress.state)) return;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [progress, load]);

  const counts = useMemo(() => {
    const result: Record<string, number> = { ALL: findings.length };
    for (const finding of findings) {
      result[finding.verification_status] =
        (result[finding.verification_status] ?? 0) + 1;
    }
    return result;
  }, [findings]);

  const visibleFindings = useMemo(
    () =>
      filter === "ALL"
        ? findings
        : findings.filter((finding) => finding.verification_status === filter),
    [findings, filter]
  );

  async function cancel() {
    setCancelling(true);
    try {
      await cancelRun(id);
      await load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setCancelling(false);
    }
  }

  if (error && !progress) {
    return (
      <section>
        <h1>Run {id}</h1>
        <p role="alert">{error}</p>
      </section>
    );
  }

  if (!progress) {
    return (
      <section>
        <h1>Run {id}</h1>
        <p>Loading run…</p>
      </section>
    );
  }

  const partial = PARTIAL.has(progress.state);
  const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api";
  const journeys = progress.journeys ?? [];

  return (
    <section>
      <h1>Run {id}</h1>
      <RunState state={progress.state} />
      {error ? <p role="alert">{error}</p> : null}
      {ACTIVE.has(progress.state) ? (
        <button type="button" onClick={cancel} disabled={cancelling}>
          {cancelling ? "Cancelling…" : "Cancel run"}
        </button>
      ) : null}
      {partial ? (
        <div>
          <p>Partial results preserved</p>
          <p className="mono">
            Termination reason: {progress.termination_reason ?? "unknown"}
          </p>
        </div>
      ) : null}
      {progress.state === "COMPLETED" ? <p>Audit complete.</p> : null}
      {TERMINAL.has(progress.state) ? (
        <p>
          <a href={`${apiBase}/runs/${id}/report.md`}>Export report (Markdown)</a>{" "}
          <a href={`${apiBase}/runs/${id}/report`}>Export report (JSON)</a>{" "}
          <a href={`${apiBase}/runs/${id}/report.sarif`}>Export report (SARIF)</a>
        </p>
      ) : null}

      <dl className="mono">
        {progress.target_url ? (
          <>
            <dt>Target</dt>
            <dd>{progress.target_url}</dd>
          </>
        ) : null}
        {progress.objective ? (
          <>
            <dt>Objective</dt>
            <dd>{progress.objective}</dd>
          </>
        ) : null}
        {progress.mode ? (
          <>
            <dt>Mode</dt>
            <dd>{progress.mode}</dd>
          </>
        ) : null}
        {progress.budget ? (
          <>
            <dt>Budget</dt>
            <dd>
              {progress.budget.spent_units} / {progress.budget.limit_units} units
            </dd>
          </>
        ) : null}
        <dt>Journeys</dt>
        <dd>{progress.journeys_count}</dd>
        <dt>Candidates</dt>
        <dd>{progress.candidates_count}</dd>
        <dt>Confirmed</dt>
        <dd>{progress.confirmed_count}</dd>
      </dl>

      <h2>Agents</h2>
      {progress.agents.length === 0 ? (
        <p>No agents dispatched yet.</p>
      ) : (
        <ul>
          {progress.agents.map((agent) => (
            <li key={agent.role}>
              <span className="mono">{agent.role}</span> — {agent.state}
              {agent.usage?.cost_units ? (
                <span className="mono"> · {agent.usage.cost_units} units</span>
              ) : null}
            </li>
          ))}
        </ul>
      )}

      <h2>Journeys</h2>
      {journeys.length === 0 ? (
        <p>No journeys discovered yet.</p>
      ) : (
        <ul>
          {journeys.map((journey) => (
            <li key={journey.id}>
              <span className="mono">{journey.routes.join(" → ") || "no routes"}</span>{" "}
              <span className="status" data-tone="muted">
                {journey.status}
              </span>{" "}
              <span>
                {journey.step_count} steps
                {journey.discovered_by ? ` · ${journey.discovered_by}` : ""}
              </span>
            </li>
          ))}
        </ul>
      )}

      <h2>Findings</h2>
      {findings.length === 0 ? (
        <p>No findings recorded.</p>
      ) : (
        <>
          <label>
            Filter by verification status
            <select
              aria-label="Filter by verification status"
              value={filter}
              onChange={(event) => setFilter(event.target.value as Filter)}
            >
              {FILTERS.map((value) => (
                <option key={value} value={value}>
                  {value} ({counts[value] ?? 0})
                </option>
              ))}
            </select>
          </label>
          {visibleFindings.length === 0 ? (
            <p>No findings with this verification status.</p>
          ) : (
            <ul>
              {visibleFindings.map((finding) => (
                <li key={finding.id}>
                  <Link href={`/runs/${id}/findings/${finding.id}`}>
                    {finding.title}
                  </Link>{" "}
                  <span className="status" data-tone={findingTone(finding)}>
                    {findingLabel(finding)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
