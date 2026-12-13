"use client";

import { useState } from "react";

export default function NewRunPage() {
  const [targetUrl, setTargetUrl] = useState("");
  const [objective, setObjective] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState(false);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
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
    setCreated(true);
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
        {created ? <p role="status">Run created</p> : null}
        <button type="submit">Start run</button>
      </form>
    </section>
  );
}
