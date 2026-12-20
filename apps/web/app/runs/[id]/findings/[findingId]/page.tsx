"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import {
  Evidence,
  type ArtifactView,
} from "../../../../../components/evidence/states";
import { FixCheck } from "../../../../../components/fix-check";
import {
  ApiError,
  getArtifactUrl,
  getFinding,
  type EvidenceItem,
  type FindingDetail,
} from "../../../../../lib/api/client";

type TraceStepView = {
  tool: string;
  detail: string;
};

type ArtifactState = {
  item: EvidenceItem;
  view: ArtifactView;
  content?: string;
  imageUrl?: string;
  steps?: TraceStepView[];
};

function parseTrace(content: string): TraceStepView[] {
  try {
    const parsed = JSON.parse(content);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((step) => step && typeof step === "object")
      .map((step) => ({
        tool: String(step.tool ?? "action"),
        detail: JSON.stringify(step.params ?? {}),
      }));
  } catch {
    return [];
  }
}

async function loadEvidence(item: EvidenceItem): Promise<ArtifactState> {
  if (item.redaction_status === "WITHHELD") {
    return { item, view: { redaction_status: "WITHHELD" } };
  }
  let url = "";
  try {
    const signed = await getArtifactUrl(item.artifact_id);
    url = signed.url;
  } catch (err) {
    if (err instanceof ApiError && err.status === 410) {
      return { item, view: { redaction_status: "CLEAN", url_state: "expired" } };
    }
    return { item, view: { redaction_status: "CLEAN", load_state: "error" } };
  }
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`Evidence fetch failed: ${response.status}`);
    if (item.kind === "screenshot") {
      const blob = await response.blob();
      return {
        item,
        view: { redaction_status: "CLEAN" },
        imageUrl: URL.createObjectURL(blob),
      };
    }
    const content = await response.text();
    return {
      item,
      view: { redaction_status: "CLEAN" },
      content,
      steps: item.role === "trace" ? parseTrace(content) : undefined,
    };
  } catch {
    return { item, view: { redaction_status: "CLEAN", load_state: "error" } };
  }
}

export default function FindingDetailPage() {
  const params = useParams<{ id: string; findingId: string }>();
  const id = params.id;
  const findingId = params.findingId;
  const [finding, setFinding] = useState<FindingDetail | null>(null);
  const [artifacts, setArtifacts] = useState<ArtifactState[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const load = useCallback(async () => {
    try {
      const data = await getFinding(findingId);
      setFinding(data);
      setError(null);
      setArtifacts(await Promise.all(data.evidence.map(loadEvidence)));
    } catch (err) {
      setError((err as Error).message);
    }
  }, [findingId]);

  useEffect(() => {
    load();
  }, [load, reloadKey]);

  if (error && !finding) {
    return (
      <article>
        <h1>Finding {findingId}</h1>
        <p role="alert">{error}</p>
      </article>
    );
  }
  if (!finding) {
    return (
      <article>
        <h1>Finding {findingId}</h1>
        <p>Loading finding…</p>
      </article>
    );
  }

  const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api";
  const reload = () => setReloadKey((key) => key + 1);
  const reproductionSteps =
    artifacts.find((artifact) => artifact.item.role === "trace")?.steps ?? [];
  const confirmed = finding.verification_status === "CONFIRMED";
  const expectationRejected = finding.expectation_status === "REJECTED";
  const bannerTone = finding.release_eligible
    ? "verified"
    : expectationRejected || confirmed
      ? "suspected"
      : "muted";
  const bannerLabel = expectationRejected
    ? "Expectation rejected — cannot authorize a blocker"
    : finding.release_eligible
      ? "Fully confirmed"
      : confirmed
        ? finding.evidence_completeness !== "COMPLETE"
          ? "Confirmed — evidence incomplete"
          : "Confirmed — expectation unreviewed"
        : "Suspected — not independently verified";

  return (
    <article>
      <p>
        <Link href={`/runs/${id}`}>Back to run</Link>
      </p>
      <h1>{finding.title}</h1>
      <div className="trust-banner" data-tone={bannerTone} role="note">
        <p className="status">{bannerLabel}</p>
        <p className="trust-note">
          Independent verification: deterministic trace replay in fresh browser contexts — no
          LLM judgment.
        </p>
      </div>
      <dl className="mono">
        <dt>Category</dt>
        <dd>{finding.category}</dd>
        <dt>Severity</dt>
        <dd>{finding.severity}</dd>
        <dt>Confidence</dt>
        <dd>{finding.confidence}</dd>
        <dt>Verification</dt>
        <dd>{finding.verification_status}</dd>
        <dt>Evidence</dt>
        <dd>{finding.evidence_completeness}</dd>
        <dt>Release eligible</dt>
        <dd>{finding.release_eligible ? "yes" : "no"}</dd>
        <dt>Expected</dt>
        <dd>{finding.expected}</dd>
        <dt>Actual</dt>
        <dd>{finding.actual}</dd>
        {finding.routes.length > 0 ? (
          <>
            <dt>Routes</dt>
            <dd>{finding.routes.join(", ")}</dd>
          </>
        ) : null}
        {finding.elements.length > 0 ? (
          <>
            <dt>Elements</dt>
            <dd>{finding.elements.join(", ")}</dd>
          </>
        ) : null}
      </dl>

      {finding.assertion ? (
        <>
          <h2>Observable assertion</h2>
          <p className="mono assertion-line">
            {finding.assertion.kind}({finding.assertion.target}) expects{" "}
            {finding.assertion.expected}
          </p>
        </>
      ) : null}

      <h2>Expectation provenance</h2>
      <dl className="mono">
        <dt>Status</dt>
        <dd>{finding.expectation_status ?? "UNREVIEWED"}</dd>
        {finding.expectation_source ? (
          <>
            <dt>Source</dt>
            <dd>{JSON.stringify(finding.expectation_source)}</dd>
          </>
        ) : null}
        {finding.verification_reason ? (
          <>
            <dt>Reason</dt>
            <dd>{finding.verification_reason}</dd>
          </>
        ) : null}
      </dl>

      <h2>Verification attempts</h2>
      {finding.verification_attempts.length === 0 ? (
        <p>No verification attempts recorded.</p>
      ) : (
        <ul>
          {finding.verification_attempts.map((attempt) => {
            const details = attempt.assertion_results as {
              assertion?: {
                outcome?: string;
                expected?: string;
                actual?: string | null;
                reason?: string | null;
              } | null;
              error?: string | null;
              reset?: string | null;
            };
            const measured = details?.assertion;
            return (
              <li key={attempt.attempt_no}>
                Attempt {attempt.attempt_no}:{" "}
                <span
                  className="mono"
                  data-tone={
                    attempt.outcome === "REPRODUCED"
                      ? "verified"
                      : attempt.outcome === "EXECUTION_FAILED"
                        ? "defect"
                        : "suspected"
                  }
                >
                  {attempt.outcome}
                </span>
                {measured ? (
                  <span className="mono">
                    {" "}
                    — measured {measured.actual ?? "n/a"}; expected{" "}
                    {measured.expected ?? "n/a"}
                    {measured.reason ? ` (${measured.reason})` : ""}
                  </span>
                ) : null}
                {details?.error ? (
                  <span className="mono"> — {details.error}</span>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}

      {reproductionSteps.length > 0 ? (
        <>
          <h2>Reproduction steps</h2>
          <ol>
            {reproductionSteps.map((step, index) => (
              <li key={`${index}-${step.tool}`}>
                <span className="mono">{step.tool}</span>{" "}
                <span className="mono">{step.detail}</span>
              </li>
            ))}
          </ol>
        </>
      ) : null}

      <h2>Evidence</h2>
      {artifacts.length === 0 ? <p>No evidence artifacts recorded.</p> : null}
      {artifacts.map((artifact) => (
        <section key={`${artifact.item.role}-${artifact.item.artifact_id}`}>
          <h3 className="mono">{artifact.item.role}</h3>
          {artifact.item.sha256 ? (
            <p className="mono evidence-hash">
              SHA-256 {artifact.item.sha256}
              {artifact.item.size !== undefined ? ` · ${artifact.item.size} bytes` : ""}
            </p>
          ) : null}
          {artifact.view.redaction_status === "WITHHELD" ||
          artifact.view.url_state === "expired" ||
          artifact.view.load_state === "error" ? (
            <Evidence artifact={artifact.view} onRetry={reload} onRefresh={reload} />
          ) : artifact.imageUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={artifact.imageUrl} alt={`${artifact.item.role} evidence`} />
          ) : (
            <pre className="mono">{artifact.content}</pre>
          )}
        </section>
      ))}

      <FixCheck findingId={findingId} runId={id} />

      <p>
        <a href={`${apiBase}/runs/${id}/report.md`}>Export report (Markdown)</a>{" "}
        <a href={`${apiBase}/runs/${id}/report`}>Export report (JSON)</a>{" "}
        <a href={`${apiBase}/findings/${findingId}/regression`}>
          Download regression test (Playwright)
        </a>
      </p>
    </article>
  );
}
