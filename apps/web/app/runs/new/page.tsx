"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ApiError, createRun, getSettings } from "../../../lib/api/client";

const MODES = ["OBSERVE", "SAFE_TEST", "SANDBOX"] as const;

export default function NewRunPage() {
  const [targetUrl, setTargetUrl] = useState("");
  const [objective, setObjective] = useState("");
  const [mode, setMode] = useState<(typeof MODES)[number]>("SAFE_TEST");
  const [budget, setBudget] = useState("200");
  const [error, setError] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    let active = true;
    getSettings()
      .then((settings) => {
        if (!active) return;
        setBudget((current) =>
          current === "200" ? String(settings.budgets.run_limit_units) : current
        );
      })
      .catch(() => {
        // Keep the default budget if settings cannot be loaded.
      });
    return () => {
      active = false;
    };
  }, []);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setRunId(null);
    try {
      new URL(targetUrl);
    } catch {
      setError("Enter a valid URL");
      return;
    }
    if (!objective.trim()) {
      setError("Enter an objective");
      return;
    }
    const limitUnits = Number.parseInt(budget, 10);
    if (!Number.isFinite(limitUnits) || limitUnits <= 0) {
      setError("Enter a valid budget");
      return;
    }
    setPending(true);
    try {
      const run = await createRun({
        target_url: targetUrl,
        objective,
        mode,
        budget: { limit_units: limitUnits },
      });
      setRunId(run.id);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) setError("Sign in required");
        else if (err.status === 403 || /authoriz/i.test(err.message))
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
        <label>
          Mode
          <select
            aria-label="Mode"
            value={mode}
            onChange={(event) => setMode(event.target.value as (typeof MODES)[number])}
          >
            {MODES.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label>
          Budget (micro-units)
          <input
            aria-label="Budget (micro-units)"
            type="number"
            min={1}
            step={1}
            value={budget}
            onChange={(event) => setBudget(event.target.value)}
          />
        </label>
        <p className="mono">Budget units: 200 = $2.00.</p>
        <p>
          <Link href="/targets">View authorized targets</Link>
        </p>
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
