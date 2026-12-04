"""Alembic on a throwaway database. Historical revisions are not rewritten."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _sync_base(url: str) -> str:
    sync = url.replace("+asyncpg", "").replace("+psycopg", "")
    if not sync.startswith("postgresql://"):
        pytest.skip("DATABASE_URL is not a Postgres URL")
    return sync.rsplit("/", 1)[0]


@pytest.fixture
def throwaway_database():
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        pytest.skip("DATABASE_URL is not set")
    admin = _sync_base(url) + "/postgres"
    name = "mig_" + uuid.uuid4().hex[:12]
    try:
        import psycopg
    except ImportError:
        pytest.skip("psycopg is not installed")
    try:
        conn = psycopg.connect(admin, autocommit=True)
    except Exception as exc:
        pytest.skip(f"Postgres is not reachable ({exc.__class__.__name__})")
    conn.execute(f'CREATE DATABASE "{name}"')
    try:
        yield name, admin
    finally:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        conn.close()


def _async_url(admin: str, name: str) -> str:
    base = admin.rsplit("/", 1)[0]
    return base.replace("postgresql://", "postgresql+asyncpg://", 1) + "/" + name


def _alembic(admin: str, name: str, *args: str) -> None:
    url = _async_url(admin, name)
    env = os.environ.copy()
    env["DATABASE_URL"] = url
    env["APP_ENV"] = "development"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "alembic failed").replace(url, "[database]")
        raise AssertionError(detail[-1500:])


def _version(admin: str, name: str) -> str:
    import psycopg

    with psycopg.connect(admin.rsplit("/", 1)[0] + "/" + name) as conn:
        row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    assert row is not None
    return str(row[0])


@pytest.mark.integration
def test_fresh_database_upgrades_to_head(throwaway_database):
    name, admin = throwaway_database
    _alembic(admin, name, "upgrade", "head")
    assert _version(admin, name) == "0007"
    import psycopg

    with psycopg.connect(admin.rsplit("/", 1)[0] + "/" + name) as conn:
        tables = {row[0] for row in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    for required in ("organizations", "incidents", "agent_runs", "attachments", "evidence_records", "upload_intents"):
        assert required in tables


@pytest.mark.integration
def test_existing_database_upgrades_from_0004(throwaway_database):
    name, admin = throwaway_database
    _alembic(admin, name, "upgrade", "0004")
    assert _version(admin, name) == "0004"
    _alembic(admin, name, "upgrade", "head")
    assert _version(admin, name) == "0007"


@pytest.mark.integration
def test_downgrade_of_0005_and_0004(throwaway_database):
    name, admin = throwaway_database
    _alembic(admin, name, "upgrade", "head")
    _alembic(admin, name, "downgrade", "0004")
    assert _version(admin, name) == "0004"
    _alembic(admin, name, "downgrade", "0003")
    assert _version(admin, name) == "0003"
    import psycopg

    with psycopg.connect(admin.rsplit("/", 1)[0] + "/" + name) as conn:
        columns = {
            row[0]
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'root_cause_hypotheses'"
            )
        }
    assert "confidence" not in columns
