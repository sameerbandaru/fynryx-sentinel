"use client";

import { Fragment, useEffect, useState } from "react";

import { getSettings, type SettingsResponse } from "../../lib/api/client";

export default function SettingsPage() {
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getSettings()
      .then((data) => {
        if (active) setSettings(data);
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
      <h1>Settings</h1>
      <p>Model and budget values are configured server-side.</p>
      {error ? <p role="alert">{error}</p> : null}
      {settings === null && !error ? <p>Loading settings…</p> : null}
      {settings !== null ? (
        <>
          <h2>Budgets</h2>
          <dl className="mono">
            <dt>Run budget</dt>
            <dd>{settings.budgets.run_limit_units} units</dd>
            <dt>Daily budget</dt>
            <dd>{settings.budgets.daily_limit_units} units</dd>
            <dt>Max concurrent runs</dt>
            <dd>{settings.budgets.max_concurrent_runs}</dd>
            <dt>Max agents per run</dt>
            <dd>{settings.budgets.max_agents_per_run}</dd>
            <dt>Max actions per agent</dt>
            <dd>{settings.budgets.max_actions_per_agent}</dd>
            <dt>Max pages per agent</dt>
            <dd>{settings.budgets.max_pages_per_agent}</dd>
            <dt>Max run seconds</dt>
            <dd>{settings.budgets.max_run_seconds}</dd>
            <dt>Verification reserve</dt>
            <dd>{settings.budgets.verification_reserve_pct}%</dd>
            <dt>Max recovery attempts</dt>
            <dd>{settings.budgets.max_recovery_attempts}</dd>
          </dl>

          <h2>Inference</h2>
          <dl className="mono">
            <dt>Provider configured</dt>
            <dd>{settings.inference.provider_configured ? "yes" : "no"}</dd>
            <dt>Base URL</dt>
            <dd>{settings.inference.base_url}</dd>
            {Object.entries(settings.inference.models).map(([role, model]) => (
              <Fragment key={role}>
                <dt>{role}</dt>
                <dd>{model || "not configured"}</dd>
              </Fragment>
            ))}
          </dl>

          <h2>Retention</h2>
          <dl className="mono">
            <dt>Artifacts</dt>
            <dd>{settings.retention_days.artifacts} days</dd>
            <dt>Runs</dt>
            <dd>{settings.retention_days.runs} days</dd>
            <dt>Benchmarks</dt>
            <dd>{settings.retention_days.benchmarks} days</dd>
          </dl>

          <h2>Evidence policy</h2>
          <p className="mono">
            Redaction policy version: {settings.redaction_policy_version}
          </p>
        </>
      ) : null}
    </section>
  );
}
