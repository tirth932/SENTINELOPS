"""Attachment leases and direct-upload intents.

Unique indexes on active runs and upload evidence are intentionally absent.
Existing databases can contain one upload row and one run row for the same
evidence key, and more than one historical run per incident. Apply those
indexes only after docs/PREFLIGHT.sql passes. This revision does not delete data.
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE attachments ADD COLUMN IF NOT EXISTS lease_until TIMESTAMP WITH TIME ZONE")
    op.execute("ALTER TABLE attachments ADD COLUMN IF NOT EXISTS claim_token UUID")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS upload_intents (
            id UUID PRIMARY KEY,
            org_id UUID NOT NULL REFERENCES organizations(id),
            incident_id UUID NOT NULL REFERENCES incidents(id),
            object_key VARCHAR(300) NOT NULL,
            filename VARCHAR(240) NOT NULL,
            media_type VARCHAR(120) NOT NULL,
            size_bytes INTEGER NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            completed_at TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_upload_intents_org_id ON upload_intents (org_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_upload_intents_incident_id ON upload_intents (incident_id)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_upload_intents_object_key ON upload_intents (object_key)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS upload_intents")
    op.execute("ALTER TABLE attachments DROP COLUMN IF EXISTS claim_token")
    op.execute("ALTER TABLE attachments DROP COLUMN IF EXISTS lease_until")
