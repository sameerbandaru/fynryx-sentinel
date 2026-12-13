const STATES = {
  QUEUED: { label: "Queued", tone: "muted" },
  RUNNING: { label: "Running", tone: "active" },
  VERIFYING: { label: "Verifying", tone: "active" },
  FINALIZING: { label: "Finalizing", tone: "active" },
  COMPLETED: { label: "Completed", tone: "verified" },
  CANCELLED: { label: "Cancelled", tone: "suspected" },
  TIMED_OUT: { label: "Timed out", tone: "suspected" },
  BUDGET_EXCEEDED: { label: "Budget exceeded", tone: "suspected" },
  FAILED: { label: "Failed", tone: "defect" },
} as const;

export function RunState({ state }: { state: keyof typeof STATES }) {
  const value = STATES[state];
  return (
    <span role="status" aria-live="polite" className="status" data-tone={value.tone}>
      {value.label}
    </span>
  );
}
