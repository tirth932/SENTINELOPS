"""Indexes for time and source filters on evidence. Fresh installs already create them."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_evidence_incident_observed ON evidence_records (incident_id, observed_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_evidence_incident_source ON evidence_records (incident_id, source_type)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_evidence_incident_source")
    op.execute("DROP INDEX IF EXISTS ix_evidence_incident_observed")
