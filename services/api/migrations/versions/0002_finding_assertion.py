"""Add findings.assertion (JSONB) so the verifier can replay assertions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "findings",
        sa.Column("assertion", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("findings", "assertion")
