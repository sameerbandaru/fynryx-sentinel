"""Initial authoritative schema (frozen snapshot).

This migration intentionally does not call ``Base.metadata.create_all`` because
the ORM metadata evolves with later migrations; using live metadata here makes
later explicit ALTER/CREATE migrations fail on a fresh database. Keep this file
frozen and add a new migration for every schema change.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB()


def _created() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        _created(),
    )
    op.create_table(
        "users",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
        _created(),
    )
    op.create_table(
        "sessions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "user_id",
            UUID,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_secret_hash", sa.String(length=64), nullable=True),
        _created(),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_sessions_user", "sessions", ["user_id"])
    op.create_index("ix_sessions_expires", "sessions", ["expires_at"])

    op.create_table(
        "authorized_targets",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "project_id",
            UUID,
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("url_pattern", sa.String(length=500), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("approved_by", sa.String(length=200), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.String(length=200), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("project_id", "url_pattern"),
    )

    op.create_table(
        "runs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "project_id",
            UUID,
            sa.ForeignKey("projects.id"),
            nullable=False,
        ),
        sa.Column(
            "authorized_target_id",
            UUID,
            sa.ForeignKey("authorized_targets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("target_url", sa.String(length=1000), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column(
            "state", sa.String(length=32), nullable=False, server_default="QUEUED"
        ),
        sa.Column("termination_reason", sa.String(length=64), nullable=True),
        sa.Column("policy_snapshot", JSONB, nullable=False),
        sa.Column(
            "policy_epoch", sa.Integer(), nullable=False, server_default=sa.text("1")
        ),
        sa.Column("owner_worker", sa.String(length=200), nullable=True),
        sa.Column("attempt_id", UUID, nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cancel_requested",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "budget_limit_units",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "budget_spent_units",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "budget_reserved_units",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        _created(),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_runs_state", "runs", ["state"])
    op.create_index("ix_runs_lease", "runs", ["lease_expires_at"])
    op.create_index("ix_runs_target", "runs", ["authorized_target_id"])

    op.create_table(
        "run_transitions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "run_id",
            UUID,
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_state", sa.String(length=32), nullable=True),
        sa.Column("to_state", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("actor", sa.String(length=200), nullable=True),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_transitions_run_at", "run_transitions", ["run_id", "at"])

    op.create_table(
        "run_reports",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "run_id",
            UUID,
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default="pending"
        ),
        sa.Column("snapshot", JSONB, nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.UniqueConstraint("run_id", "version"),
    )
    op.create_index("ix_reports_run_status", "run_reports", ["run_id", "status"])

    op.create_table(
        "outbox",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("aggregate_id", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_outbox_unpublished",
        "outbox",
        ["published_at"],
        postgresql_where=sa.text("published_at is null"),
    )
    op.create_table(
        "outbox_consumed",
        sa.Column("event_id", sa.String(length=64), primary_key=True),
    )

    op.create_table(
        "agent_executions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "run_id",
            UUID,
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column(
            "state", sa.String(length=32), nullable=False, server_default="PENDING"
        ),
        sa.Column("attempt_id", UUID, nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "usage",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.create_index("ix_agent_executions_run", "agent_executions", ["run_id"])

    op.create_table(
        "journeys",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "run_id",
            UUID,
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("discovered_by", sa.String(length=64), nullable=True),
        sa.Column("steps", JSONB, nullable=False),
        sa.Column("routes", JSONB, nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default="DISCOVERED"
        ),
        sa.Column("claimed_by", sa.String(length=64), nullable=True),
        sa.Column("claim_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_journeys_run_status", "journeys", ["run_id", "status"])

    op.create_table(
        "findings",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "run_id",
            UUID,
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fingerprint", sa.String(length=128), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("verification_status", sa.String(length=16), nullable=False),
        sa.Column(
            "evidence_completeness",
            sa.String(length=16),
            nullable=False,
            server_default="INCOMPLETE",
        ),
        sa.Column(
            "release_eligible",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("expected", sa.Text(), nullable=False),
        sa.Column("actual", sa.Text(), nullable=False),
        sa.Column("routes", JSONB, nullable=False),
        sa.Column("elements", JSONB, nullable=False),
        sa.Column(
            "failure_signature",
            sa.String(length=128),
            nullable=False,
            server_default="",
        ),
        sa.UniqueConstraint("run_id", "fingerprint"),
    )

    op.create_table(
        "benchmark_runs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "run_id",
            UUID,
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("environment", sa.String(length=16), nullable=False),
        sa.Column("config", JSONB, nullable=False),
        sa.Column("result", JSONB, nullable=True),
        _created(),
    )
    op.create_table(
        "adjudications",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "finding_id",
            UUID,
            sa.ForeignKey("findings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "benchmark_run_id",
            UUID,
            sa.ForeignKey("benchmark_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("outcome", sa.String(length=8), nullable=False),
        sa.Column("reviewer", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_adjudications_finding", "adjudications", ["finding_id"])

    op.create_table(
        "artifacts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "run_id",
            UUID,
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False, unique=True),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column(
            "redaction_status",
            sa.String(length=16),
            nullable=False,
            server_default="CLEAN",
        ),
        sa.Column("policy_version", sa.String(length=32), nullable=False),
        _created(),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_artifacts_run_kind", "artifacts", ["run_id", "kind"])
    op.create_index("ix_artifacts_expires", "artifacts", ["expires_at"])

    op.create_table(
        "finding_evidence",
        sa.Column(
            "finding_id",
            UUID,
            sa.ForeignKey("findings.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "artifact_id",
            UUID,
            sa.ForeignKey("artifacts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("role", sa.String(length=32), primary_key=True),
    )
    op.create_table(
        "verification_attempts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "finding_id",
            UUID,
            sa.ForeignKey("findings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("assertion_results", JSONB, nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("finding_id", "attempt_no"),
    )
    op.create_table(
        "budget_reservations",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "run_id",
            UUID,
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_id", sa.String(length=64), nullable=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column(
            "state", sa.String(length=16), nullable=False, server_default="RESERVED"
        ),
        sa.Column("estimated", sa.Integer(), nullable=False),
        sa.Column("actual", sa.Integer(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fencing_attempt_id", UUID, nullable=True),
    )
    op.create_index(
        "ix_reservations_run_state", "budget_reservations", ["run_id", "state"]
    )
    op.create_index(
        "ix_reservations_expires", "budget_reservations", ["expires_at"]
    )
    op.create_table(
        "daily_spend",
        sa.Column("spend_date", sa.Date(), primary_key=True),
        sa.Column(
            "spent_units", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "reserved_units", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "limit_units", sa.Integer(), nullable=False, server_default=sa.text("2000")
        ),
    )


def downgrade() -> None:
    for table in (
        "daily_spend",
        "budget_reservations",
        "verification_attempts",
        "finding_evidence",
        "artifacts",
        "adjudications",
        "benchmark_runs",
        "findings",
        "journeys",
        "agent_executions",
        "outbox_consumed",
        "outbox",
        "run_reports",
        "run_transitions",
        "runs",
        "authorized_targets",
        "sessions",
        "users",
        "projects",
    ):
        op.drop_table(table)
