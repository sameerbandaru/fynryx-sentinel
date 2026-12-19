"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { listRuns, type RunSummary } from "../../lib/api/client";

export default function RunsPage() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    listRuns()
      .then((items) => {
        if (active) setRuns(items);
      })
      .catch((err: Error) => {
        if (active) setError(err.message);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <section>
      <header>
        <h1>Runs</h1>
        <Link href="/runs/new">New run</Link>
      </header>
      {error ? <p role="alert">{error}</p> : null}
      {runs === null && !error ? <p>Loading runs…</p> : null}
      {runs !== null && runs.length === 0 ? (
        <p>No runs yet. Start one to see agents explore a target.</p>
      ) : null}
      {runs !== null && runs.length > 0 ? (
        <ul>
          {runs.map((run) => (
            <li key={run.id}>
              <Link href={`/runs/${run.id}`}>{run.id}</Link>{" "}
              <span className="status" data-tone="muted">
                {run.state}
              </span>{" "}
              <span className="mono">{run.target_url}</span>
              {run.objective ? (
                <span> — {run.objective}</span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
