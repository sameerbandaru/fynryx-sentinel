"""Add provider link table for Plane work-item synchronization."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("internal_type", sa.String(length=32), nullable=False),
        sa.Column("internal_id", sa.String(length=200), nullable=False),
        sa.Column("external_type", sa.String(length=32), nullable=False),
        sa.Column("external_id", sa.String(length=200), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "project_id", "provider", "internal_type", "internal_id"
        ),
    )
    op.create_index(
        "ix_integration_links_project",
        "integration_links",
        ["project_id", "provider"],
    )
    op.create_index(
        "ix_integration_links_external",
        "integration_links",
        ["provider", "external_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_integration_links_external", table_name="integration_links")
    op.drop_index("ix_integration_links_project", table_name="integration_links")
    op.drop_table("integration_links")
