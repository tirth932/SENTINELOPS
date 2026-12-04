"""Nullable lease and claim token on agent runs. Existing rows stay claimable."""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 creates the current models. A fresh database already has these columns.
    op.execute("ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS lease_until TIMESTAMP WITH TIME ZONE")
    op.execute("ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS claim_token UUID")


def downgrade() -> None:
    op.execute("ALTER TABLE agent_runs DROP COLUMN IF EXISTS claim_token")
    op.execute("ALTER TABLE agent_runs DROP COLUMN IF EXISTS lease_until")
