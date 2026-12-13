export type ArtifactView = {
  redaction_status: "CLEAN" | "REDACTED" | "WITHHELD";
  load_state?: "ok" | "error";
  url_state?: "ok" | "expired";
};

function Notice({
  tone,
  children,
  action,
}: {
  tone?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div data-tone={tone} role="note">
      <p>{children}</p>
      {action}
    </div>
  );
}

export function Evidence({
  artifact,
  onRetry,
  onRefresh,
}: {
  artifact: ArtifactView;
  onRetry?: () => void;
  onRefresh?: () => void;
}) {
  if (artifact.redaction_status === "WITHHELD") {
    return <Notice tone="suspected">Evidence withheld by redaction policy</Notice>;
  }
  if (artifact.load_state === "error") {
    return (
      <Notice tone="defect" action={<button onClick={onRetry}>Retry</button>}>
        Evidence failed to load
      </Notice>
    );
  }
  if (artifact.url_state === "expired") {
    return (
      <Notice action={<button onClick={onRefresh}>Refresh evidence</button>}>
        Evidence link expired
      </Notice>
    );
  }
  return <p className="mono">Evidence available</p>;
}
