"""Open investigations and evidence files. Does not drop existing rows.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE services ADD COLUMN IF NOT EXISTS environment varchar(40) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE services ADD COLUMN IF NOT EXISTS service_url varchar(400) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE services ADD COLUMN IF NOT EXISTS owner varchar(160) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE incidents ALTER COLUMN service_id DROP NOT NULL")
    op.execute("ALTER TABLE incidents ALTER COLUMN description SET DEFAULT ''")
    op.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS started_at timestamptz")
    op.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS mode varchar(16) NOT NULL DEFAULT 'sandbox'")
    op.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS environment varchar(40) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS expected_behavior text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS actual_behavior text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS impact text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS endpoint varchar(400) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS notes text NOT NULL DEFAULT ''")
    op.execute(
        """
        UPDATE incidents
        SET mode = CASE WHEN scenario_key IS NULL AND data_origin <> 'simulated' THEN 'real' ELSE 'sandbox' END
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS attachments (
            id uuid PRIMARY KEY,
            org_id uuid NOT NULL REFERENCES organizations(id),
            incident_id uuid NOT NULL REFERENCES incidents(id),
            object_key varchar(300) NOT NULL,
            filename varchar(240) NOT NULL,
            media_type varchar(120) NOT NULL,
            size_bytes integer NOT NULL,
            sha256 varchar(64) NOT NULL,
            status varchar(32) NOT NULL DEFAULT 'uploaded',
            error text NOT NULL DEFAULT '',
            created_by uuid REFERENCES users(id),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_attachment_incident_sha UNIQUE (incident_id, sha256)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_attachments_org ON attachments (org_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_attachments_incident ON attachments (incident_id)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS extraction_jobs (
            id uuid PRIMARY KEY,
            attachment_id uuid NOT NULL REFERENCES attachments(id),
            status varchar(32) NOT NULL DEFAULT 'pending',
            detail text NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_extraction_attachment ON extraction_jobs (attachment_id)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS connector_configs (
            id uuid PRIMARY KEY,
            org_id uuid NOT NULL REFERENCES organizations(id),
            kind varchar(40) NOT NULL,
            status varchar(32) NOT NULL DEFAULT 'not_configured',
            scope varchar(32) NOT NULL DEFAULT 'read_only',
            detail text NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_connector_org_kind UNIQUE (org_id, kind)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS connector_configs")
    op.execute("DROP TABLE IF EXISTS extraction_jobs")
    op.execute("DROP TABLE IF EXISTS attachments")
