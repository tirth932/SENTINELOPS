"""Apply Alembic revisions under the reserved session advisory lock.

Production and Vercel do not call this on startup. Run it once per deploy:

    python -m app.migrate
"""

from __future__ import annotations

from urllib.parse import urlsplit

from alembic.config import Config

from alembic import command
from app.config import derive_database_urls, get_settings
from app.services.locks import MIGRATION_LOCK


def direct_migration_dsn(database_url: str) -> str:
    _, _, dsn = derive_database_urls(database_url)
    host = (urlsplit(dsn).hostname or "").lower()
    if "-pooler" in host:
        raise RuntimeError("Migrations need the direct Postgres host, not the transaction pooler.")
    return dsn


def locked_upgrade() -> None:
    import psycopg

    settings = get_settings()
    dsn = direct_migration_dsn(settings.database_url)
    with psycopg.connect(dsn, autocommit=True) as connection:
        locked = connection.execute(
            "SELECT pg_try_advisory_lock(%s::integer, %s::integer)",
            MIGRATION_LOCK,
        ).fetchone()
        if locked is None or not locked[0]:
            raise RuntimeError("migration lock is busy")
        try:
            command.upgrade(Config("alembic.ini"), "head")
        finally:
            connection.execute(
                "SELECT pg_advisory_unlock(%s::integer, %s::integer)",
                MIGRATION_LOCK,
            )


def main() -> None:
    locked_upgrade()


if __name__ == "__main__":
    main()
