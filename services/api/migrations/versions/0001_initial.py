"""Initial authoritative schema.

The initial migration is metadata-driven so it can never drift from the
SQLAlchemy models. Later migrations are written explicitly.
"""

from alembic import op

from db.models import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
