"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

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

export default function RunDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [progress, setProgress] = useState<RunProgress | null>(null);
  const [findings, setFindings] = useState<FindingSummary[]>([]);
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

      <dl className="mono">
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
            </li>
          ))}
        </ul>
      )}

      <h2>Findings</h2>
      {findings.length === 0 ? (
        <p>No findings recorded.</p>
      ) : (
        <ul>
          {findings.map((finding) => (
            <li key={finding.id}>
              <Link href={`/runs/${id}/findings/${finding.id}`}>
                {finding.title}
              </Link>{" "}
              <span className="mono">{finding.verification_status}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
