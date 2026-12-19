"use client";

import { useEffect, useState } from "react";

import { listTargets, type Target } from "../../lib/api/client";

const STATUS_LABEL: Record<Target["status"], string> = {
  ACTIVE: "Active",
  EXPIRED: "Expired",
  REVOKED: "Revoked",
  INACTIVE: "Inactive",
};

const STATUS_TONE: Record<Target["status"], string> = {
  ACTIVE: "verified",
  EXPIRED: "suspected",
  REVOKED: "muted",
  INACTIVE: "muted",
};

export default function TargetsPage() {
  const [targets, setTargets] = useState<Target[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    listTargets()
      .then((items) => {
        if (active) setTargets(items);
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
      <h1>Authorized targets</h1>
      <p>Targets are approved manually for the private MVP.</p>
      {error ? <p role="alert">{error}</p> : null}
      {targets === null && !error ? <p>Loading targets…</p> : null}
      {targets !== null && targets.length === 0 ? (
        <p>No authorized targets.</p>
      ) : null}
      {targets !== null && targets.length > 0 ? (
        <ul>
          {targets.map((target) => (
            <li key={target.id}>
              <span className="mono">{target.url_pattern}</span>{" "}
              <span className="status" data-tone={STATUS_TONE[target.status]}>
                {STATUS_LABEL[target.status]}
              </span>{" "}
              <span className="mono">{target.mode}</span>
              {target.approved_by ? (
                <span> — approved by {target.approved_by}</span>
              ) : null}
              {target.expires_at ? (
                <span className="mono"> — expires {target.expires_at}</span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
