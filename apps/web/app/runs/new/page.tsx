"use client";

import Link from "next/link";
import { useState } from "react";

import { ApiError, createRun } from "../../../lib/api/client";

export default function NewRunPage() {
  const [targetUrl, setTargetUrl] = useState("");
  const [objective, setObjective] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setRunId(null);
    let host = "";
    try {
      host = new URL(targetUrl).hostname;
    } catch {
      setError("Enter a valid URL");
      return;
    }
    if (!["demo-booking", "localhost"].includes(host)) {
      setError("Target is not authorized");
      return;
    }
    setPending(true);
    try {
      const run = await createRun({ target_url: targetUrl, objective });
      setRunId(run.id);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) setError("Sign in required");
        else if (err.status === 403 || err.status === 422)
          setError("Target is not authorized");
        else setError(err.message);
      } else {
        setError("Unable to reach the API");
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <section>
      <h1>New run</h1>
      <form onSubmit={submit}>
        <label>
          Target URL
          <input
            aria-label="Target URL"
            value={targetUrl}
            onChange={(event) => setTargetUrl(event.target.value)}
          />
        </label>
        <label>
          Objective
          <textarea
            aria-label="Objective"
            value={objective}
            onChange={(event) => setObjective(event.target.value)}
          />
        </label>
        {error ? <p role="alert">{error}</p> : null}
        {runId ? (
          <p role="status">
            Run created{" "}
            <Link href={`/runs/${runId}`}>{runId}</Link>
          </p>
        ) : null}
        <button type="submit" disabled={pending}>
          {pending ? "Starting…" : "Start run"}
        </button>
      </form>
    </section>
  );
}
