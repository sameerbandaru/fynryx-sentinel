import Link from "next/link";

import { listRuns } from "../../lib/api/client";

export default async function RunsPage() {
  const runs = await listRuns();
  return (
    <section>
      <header>
        <h1>Runs</h1>
        <Link href="/runs/new">New run</Link>
      </header>
      {runs.length === 0 ? (
        <p>No runs yet. Start one to see agents explore a target.</p>
      ) : (
        <ul>
          {runs.map((run) => (
            <li key={run.id}>
              <Link href={`/runs/${run.id}`}>{run.id}</Link>{" "}
              <span className="status" data-tone="muted">
                {run.state}
              </span>{" "}
              <span className="mono">{run.target_url}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
