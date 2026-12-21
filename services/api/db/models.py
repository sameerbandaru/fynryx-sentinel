from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


def _pk() -> Mapped[UUID]:
    return mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[UUID] = _pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = _created()


class User(Base):
    __tablename__ = "users"
    id: Mapped[UUID] = _pk()
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="member")
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[UUID] = _pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    csrf_secret_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _created()
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_sessions_user", "user_id"), Index("ix_sessions_expires", "expires_at"))


class AuthorizedTarget(Base):
    __tablename__ = "authorized_targets"
    id: Mapped[UUID] = _pk()
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    url_pattern: Mapped[str] = mapped_column(String(500), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="OBSERVE")
    approved_by: Mapped[str | None] = mapped_column(String(200))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[str | None] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    __table_args__ = (UniqueConstraint("project_id", "url_pattern"),)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[UUID] = _pk()
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), nullable=False)
    authorized_target_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("authorized_targets.id", ondelete="SET NULL")
    )
    target_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="QUEUED", server_default="QUEUED")
    termination_reason: Mapped[str | None] = mapped_column(String(64))
    policy_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    policy_epoch: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    owner_worker: Mapped[str | None] = mapped_column(String(200))
    attempt_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    budget_limit_units: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    budget_spent_units: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    budget_reserved_units: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    created_at: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_runs_state", "state"),
        Index("ix_runs_lease", "lease_expires_at"),
        Index("ix_runs_target", "authorized_target_id"),
    )


class RunTransition(Base):
    __tablename__ = "run_transitions"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    from_state: Mapped[str | None] = mapped_column(String(32))
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(200))
    actor: Mapped[str | None] = mapped_column(String(200))
    at: Mapped[datetime] = _created()
    __table_args__ = (Index("ix_transitions_run_at", "run_id", "at"),)


class RunReport(Base):
    __tablename__ = "run_reports"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    snapshot: Mapped[dict | None] = mapped_column(JSONB)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        UniqueConstraint("run_id", "version"),
        Index("ix_reports_run_status", "run_id", "status"),
    )


class Outbox(Base):
    __tablename__ = "outbox"
    id: Mapped[UUID] = _pk()
    aggregate_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        Index("ix_outbox_unpublished", "published_at", postgresql_where=text("published_at is null")),
    )


class OutboxConsumed(Base):
    __tablename__ = "outbox_consumed"
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)


class AgentExecution(Base):
    __tablename__ = "agent_executions"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", server_default="PENDING")
    attempt_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    usage: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    __table_args__ = (Index("ix_agent_executions_run", "run_id"),)


class Journey(Base):
    __tablename__ = "journeys"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    discovered_by: Mapped[str | None] = mapped_column(String(64))
    steps: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    routes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DISCOVERED", server_default="DISCOVERED")
    claimed_by: Mapped[str | None] = mapped_column(String(64))
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_journeys_run_status", "run_id", "status"),)


class Finding(Base):
    __tablename__ = "findings"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_completeness: Mapped[str] = mapped_column(String(16), nullable=False, default="INCOMPLETE", server_default="INCOMPLETE")
    release_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    expected: Mapped[str] = mapped_column(Text, nullable=False)
    actual: Mapped[str] = mapped_column(Text, nullable=False)
    routes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    elements: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    failure_signature: Mapped[str] = mapped_column(String(128), nullable=False, default="", server_default="")
    assertion: Mapped[dict | None] = mapped_column(JSONB)
    expectation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNREVIEWED", server_default="UNREVIEWED"
    )
    expectation_source: Mapped[dict | None] = mapped_column(JSONB)
    verification_reason: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("run_id", "fingerprint"),)


class FindingEvidence(Base):
    __tablename__ = "finding_evidence"
    finding_id: Mapped[UUID] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"), primary_key=True
    )
    artifact_id: Mapped[UUID] = mapped_column(
        ForeignKey("artifacts.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(32), primary_key=True)


class VerificationAttempt(Base):
    __tablename__ = "verification_attempts"
    id: Mapped[UUID] = _pk()
    finding_id: Mapped[UUID] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    assertion_results: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("finding_id", "attempt_no"),)


class Artifact(Base):
    __tablename__ = "artifacts"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    redaction_status: Mapped[str] = mapped_column(String(16), nullable=False, default="CLEAN", server_default="CLEAN")
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_artifacts_run_kind", "run_id", "kind"), Index("ix_artifacts_expires", "expires_at"))


class BudgetReservationRow(Base):
    __tablename__ = "budget_reservations"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="RESERVED", server_default="RESERVED")
    estimated: Mapped[int] = mapped_column(Integer, nullable=False)
    actual: Mapped[int | None] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fencing_attempt_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    __table_args__ = (
        Index("ix_reservations_run_state", "run_id", "state"),
        Index("ix_reservations_expires", "expires_at"),
    )


class DailySpend(Base):
    __tablename__ = "daily_spend"
    spend_date: Mapped[date] = mapped_column(Date, primary_key=True)
    spent_units: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    reserved_units: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    limit_units: Mapped[int] = mapped_column(Integer, nullable=False, default=2000, server_default=text("2000"))


class Adjudication(Base):
    __tablename__ = "adjudications"
    id: Mapped[UUID] = _pk()
    finding_id: Mapped[UUID] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), nullable=False)
    benchmark_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="SET NULL")
    )
    outcome: Mapped[str] = mapped_column(String(8), nullable=False)
    reviewer: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = _created()
    __table_args__ = (Index("ix_adjudications_finding", "finding_id"),)


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    result: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created()


class Comparison(Base):
    __tablename__ = "comparisons"
    id: Mapped[UUID] = _pk()
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    original_report_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("run_reports.id", ondelete="SET NULL")
    )
    parent_comparison_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("comparisons.id", ondelete="SET NULL")
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = _created()
    __table_args__ = (Index("ix_comparisons_run", "run_id"),)


class ProjectMember(Base):
    __tablename__ = "project_members"
    id: Mapped[UUID] = _pk()
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="viewer")
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    __table_args__ = (
        UniqueConstraint("project_id", "user_id"),
        Index("ix_project_members_project", "project_id"),
    )


class RuleApproval(Base):
    __tablename__ = "rule_approvals"
    id: Mapped[UUID] = _pk()
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    rule_id: Mapped[str] = mapped_column(String(200), nullable=False)
    rule_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    rule: Mapped[dict] = mapped_column(JSONB, nullable=False)
    author_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    approver_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[datetime] = _created()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_rule_approvals_project", "project_id"),)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[UUID] = _pk()
    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL")
    )
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(200))
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = _created()
    __table_args__ = (Index("ix_audit_events_project", "project_id"),)


class IntegrationLink(Base):
    __tablename__ = "integration_links"
    id: Mapped[UUID] = _pk()
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    internal_type: Mapped[str] = mapped_column(String(32), nullable=False)
    internal_id: Mapped[str] = mapped_column(String(200), nullable=False)
    external_type: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()
    __table_args__ = (
        UniqueConstraint("project_id", "provider", "internal_type", "internal_id"),
        Index("ix_integration_links_project", "project_id", "provider"),
        Index("ix_integration_links_external", "provider", "external_id"),
    )


class MonitoredCheck(Base):
    __tablename__ = "monitored_checks"
    id: Mapped[UUID] = _pk()
    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL")
    )
    finding_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("findings.id", ondelete="SET NULL")
    )
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    owner: Mapped[str | None] = mapped_column(String(200))
    rule: Mapped[dict] = mapped_column(JSONB, nullable=False)
    candidate_target_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("authorized_targets.id", ondelete="SET NULL")
    )
    reference_target_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("authorized_targets.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    first_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_pass_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_result: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created()
    __table_args__ = (Index("ix_monitored_checks_project", "project_id"),)
