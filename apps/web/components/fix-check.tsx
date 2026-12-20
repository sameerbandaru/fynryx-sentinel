"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  ApiError,
  listApprovedRules,
  listComparisons,
  listTargets,
  startFixComparison,
  type ApprovedRule,
  type ComparisonCase,
  type ComparisonRecord,
  type Target,
} from "../lib/api/client";

function attemptText(attempts: { status: string; measurement?: { actual?: string | null; expected?: string | null; outcome?: string | null } | null }[] | undefined): string {
  if (!attempts || attempts.length === 0) return "no attempt";
  return attempts
    .map((attempt) => {
      const measured = attempt.measurement?.actual;
      if (measured !== undefined && measured !== null) {
        return `${attempt.status} (measured ${measured})`;
      }
      return attempt.status;
    })
    .join(", ");
}

function headline(comparison: ComparisonRecord): string {
  const payload = comparison.payload;
  const cases = payload.cases ?? [];
  const defects = cases.filter(
    (item) =>
      (item.attempts?.candidate ?? []).every((a) => a.status === "assertion_failed") &&
      (item.attempts?.reference ?? []).every((a) => a.status === "passed")
  );
  const passes = cases.filter(
    (item) =>
      (item.attempts?.candidate ?? []).every((a) => a.status === "passed") &&
      (item.attempts?.reference ?? []).every((a) => a.status === "passed")
  );
  if (defects.length > 0) {
    const defect = defects[0];
    const measured = defect.attempts?.candidate?.[0]?.measurement;
    const quantity = defect.quantity ?? defect.case_id;
    const actual = measured?.actual ?? "unknown";
    const expected = measured?.expected ?? defect.expected ?? "unknown";
    return `${passes.length > 0 ? "The reported case passed. " : ""}${quantity} seats still cost ${actual} instead of ${expected}.`;
  }
  if (comparison.decision === "FIX_VERIFIED") {
    return "The fix passed every required case; the previously failing build still fails.";
  }
  return "All required cases passed on both builds.";
}

export function FixCheck({ findingId, runId }: { findingId: string; runId: string }) {
  const [rules, setRules] = useState<ApprovedRule[] | null>(null);
  const [targets, setTargets] = useState<Target[] | null>(null);
  const [comparisons, setComparisons] = useState<ComparisonRecord[] | null>(null);
  const [selectedRuleId, setSelectedRuleId] = useState("");
  const [candidateId, setCandidateId] = useState("");
  const [referenceId, setReferenceId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const load = useCallback(async () => {
    try {
      const [nextRules, nextTargets, nextComparisons] = await Promise.all([
        listApprovedRules(runId),
        listTargets(),
        listComparisons(runId),
      ]);
      setRules(nextRules);
      setTargets(nextTargets);
      setComparisons(nextComparisons);
      const quantityRule = nextRules.find((rule) => rule.kind === "QUANTITY_UNIT_FARE");
      setSelectedRuleId((current) => current || quantityRule?.id || nextRules[0]?.id || "");
      const valid = nextTargets.filter((target) => target.valid);
      setCandidateId((current) => current || valid[0]?.id || "");
      setReferenceId((current) => current || valid[1]?.id || "");
    } catch (err) {
      setError((err as Error).message);
    }
  }, [runId]);

  useEffect(() => {
    load();
  }, [load]);

  const validTargets = useMemo(
    () =>
      (targets ?? []).filter(
        (target) =>
          target.valid &&
          !target.url_pattern.includes("%") &&
          /^https?:\/\//.test(target.url_pattern)
      ),
    [targets]
  );
  const selectedRule = useMemo(
    () => (rules ?? []).find((rule) => rule.id === selectedRuleId) ?? null,
    [rules, selectedRuleId]
  );
  const cases = selectedRule?.cases ?? [];
  const latest = comparisons && comparisons.length > 0 ? comparisons[comparisons.length - 1] : null;
  const canStart =
    !starting &&
    Boolean(selectedRule) &&
    Boolean(candidateId) &&
    Boolean(referenceId) &&
    candidateId !== referenceId &&
    validTargets.length >= 2 &&
    rules !== null &&
    rules.length > 0;

  async function start() {
    if (!selectedRule) return;
    setStarting(true);
    setError(null);
    try {
      const created = await startFixComparison(findingId, {
        rule_id: selectedRule.id,
        candidate_target_id: candidateId,
        reference_target_id: referenceId,
      });
      setComparisons((current) => [...(current ?? []), created]);
    } catch (err) {
      if (err instanceof ApiError) setError(err.message);
      else setError("Unable to start comparison");
    } finally {
      setStarting(false);
    }
  }

  function downloadComparison() {
    if (!latest) return;
    const blob = new Blob([JSON.stringify(latest, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `sentinel-comparison-${latest.id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="fix-check">
      <h2>Check a fix</h2>
      {error ? <p role="alert">{error}</p> : null}
      {rules === null || targets === null ? (
        <p>Loading fix verification…</p>
      ) : rules.length === 0 ? (
        <p role="status">
          No reviewed rule is configured for this run. Fix comparison is advisory
          only and cannot block a release.
        </p>
      ) : (
        <>
          <label>
            Reviewed rule
            <select
              aria-label="Reviewed rule"
              value={selectedRuleId}
              onChange={(event) => setSelectedRuleId(event.target.value)}
            >
              {rules.map((rule) => (
                <option key={rule.id} value={rule.id}>
                  {rule.id}
                  {rule.version ? ` v${rule.version}` : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            Candidate build
            <select
              aria-label="Candidate build"
              value={candidateId}
              onChange={(event) => setCandidateId(event.target.value)}
            >
              {validTargets.map((target) => (
                <option key={target.id} value={target.id}>
                  {target.url_pattern}
                </option>
              ))}
            </select>
          </label>
          <label>
            Reference build
            <select
              aria-label="Reference build"
              value={referenceId}
              onChange={(event) => setReferenceId(event.target.value)}
            >
              {validTargets.map((target) => (
                <option key={target.id} value={target.id}>
                  {target.url_pattern}
                </option>
              ))}
            </select>
          </label>
          {validTargets.length < 2 ? (
            <p role="status">
              Two valid authorized builds are required. Expired or revoked targets
              cannot launch a comparison.
            </p>
          ) : null}
          {selectedRule?.case_error ? (
            <p role="alert">{selectedRule.case_error}</p>
          ) : (
            <>
              <h3>Required cases</h3>
              {cases.length === 0 ? (
                <p>No derived cases for this rule.</p>
              ) : (
                <ul>
                  {cases.map((item) => (
                    <li key={item.case_id} className="mono">
                      {item.quantity} seats — expected {item.expected}
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
          <button type="button" onClick={start} disabled={!canStart}>
            {starting ? "Starting comparison…" : "Start comparison"}
          </button>
        </>
      )}

      {comparisons && comparisons.length > 0 && latest ? (
        <div className="comparison-result">
          <h3>Comparison result</h3>
          <p className="fix-headline">{headline(latest)}</p>
          <p className="mono">
            Decision: {latest.decision} · Coverage: {latest.payload.cases.length} /{" "}
            {latest.payload.required_case_ids.length} required cases executed ·
            Comparison v{latest.version}
          </p>
          <table className="comparison-table">
            <thead>
              <tr>
                <th>Case</th>
                <th>Expected</th>
                <th>Candidate attempts</th>
                <th>Reference attempts</th>
                <th>Test SHA-256</th>
              </tr>
            </thead>
            <tbody>
              {latest.payload.cases.map((item: ComparisonCase) => (
                <tr key={item.case_id}>
                  <td className="mono">{item.quantity ?? item.case_id}</td>
                  <td className="mono">{item.expected ?? "—"}</td>
                  <td className="mono">{attemptText(item.attempts?.candidate)}</td>
                  <td className="mono">{attemptText(item.attempts?.reference)}</td>
                  <td className="mono">{item.test_sha256 ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mono comparison-evidence">
            Evidence IDs:{" "}
            {latest.payload.cases.flatMap((item) => item.evidence_ids ?? []).join(", ")}
          </p>
          <p>
            <button type="button" onClick={start} disabled={!canStart}>
              Rerun check
            </button>{" "}
            <button type="button" onClick={downloadComparison}>
              Download comparison JSON
            </button>
          </p>
          <details>
            <summary>Raw comparison JSON</summary>
            <pre className="mono">{JSON.stringify(latest, null, 2)}</pre>
          </details>
        </div>
      ) : null}
    </section>
  );
}
