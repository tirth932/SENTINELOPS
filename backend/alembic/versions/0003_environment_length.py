"""Allow a longer environment note on an investigation.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE incidents ALTER COLUMN environment TYPE varchar(100)")


def downgrade() -> None:
    op.execute("ALTER TABLE incidents ALTER COLUMN environment TYPE varchar(40)")
