import { Evidence, type ArtifactView } from "../../../../../components/evidence/states";

const ARTIFACT: Record<string, ArtifactView> = {
  withheld: { redaction_status: "WITHHELD" },
  expired: { redaction_status: "CLEAN", url_state: "expired" },
  loadfail: { redaction_status: "CLEAN", load_state: "error" },
};

export default async function FindingDetailPage({
  params,
}: {
  params: Promise<{ id: string; findingId: string }>;
}) {
  const { findingId } = await params;
  const unverified = findingId.startsWith("unverified");
  const withheld = findingId.startsWith("withheld");
  const artifact = ARTIFACT[withheld ? "withheld" : findingId.startsWith("expired") ? "expired" : findingId.startsWith("loadfail") ? "loadfail" : "clean"] ?? {
    redaction_status: "CLEAN",
  };
  const releaseEligible = !unverified && !withheld && artifact.redaction_status !== "WITHHELD";

  return (
    <article>
      <h1>Finding {findingId}</h1>
      <dl className="mono">
        <dt>Verification</dt>
        <dd>{unverified ? "UNVERIFIED" : "CONFIRMED"}</dd>
        <dt>Evidence</dt>
        <dd>{releaseEligible ? "COMPLETE" : "INCOMPLETE"}</dd>
        <dt>Release eligible</dt>
        <dd>{releaseEligible ? "yes" : "no"}</dd>
      </dl>
      {unverified ? <p>Suspected — not independently verified</p> : null}
      {releaseEligible ? <p>Fully confirmed</p> : null}
      <Evidence artifact={artifact} />
    </article>
  );
}
