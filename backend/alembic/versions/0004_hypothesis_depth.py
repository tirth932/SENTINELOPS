"""Hypothesis confidence and rank. Existing databases gain the columns; new ones already have them."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE root_cause_hypotheses ADD COLUMN IF NOT EXISTS confidence varchar(16)")
    op.execute("ALTER TABLE root_cause_hypotheses ADD COLUMN IF NOT EXISTS rank integer")
    op.execute("ALTER TABLE root_cause_hypotheses ADD COLUMN IF NOT EXISTS details jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE root_cause_hypotheses DROP COLUMN IF EXISTS details")
    op.execute("ALTER TABLE root_cause_hypotheses DROP COLUMN IF EXISTS rank")
    op.execute("ALTER TABLE root_cause_hypotheses DROP COLUMN IF EXISTS confidence")
