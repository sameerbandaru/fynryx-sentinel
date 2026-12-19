"""Add expectation provenance and verification reason to findings."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "findings",
        sa.Column(
            "expectation_status",
            sa.String(length=32),
            nullable=False,
            server_default="UNREVIEWED",
        ),
    )
    op.add_column(
        "findings",
        sa.Column("expectation_source", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("verification_reason", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("findings", "verification_reason")
    op.drop_column("findings", "expectation_source")
    op.drop_column("findings", "expectation_status")
