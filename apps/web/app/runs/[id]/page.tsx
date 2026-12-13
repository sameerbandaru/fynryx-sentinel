import { RunState } from "../../../components/run-state";

const PARTIAL = new Set(["CANCELLED", "TIMED_OUT", "BUDGET_EXCEEDED"]);

export default async function RunDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const state = id === "cancelled-run" ? "CANCELLED" : "COMPLETED";
  const partial = PARTIAL.has(state);

  return (
    <section>
      <h1>Run {id}</h1>
      <RunState state={state} />
      {partial ? (
        <div>
          <p>Partial results preserved</p>
          <p className="mono">Termination reason: user cancelled</p>
        </div>
      ) : (
        <p>Audit complete.</p>
      )}
    </section>
  );
}
