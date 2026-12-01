"""Two live API processes sharing one Redis. This is not two clients in one process."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import asyncpg
import pytest

PORT_A = 8121
PORT_B = 8122
ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.integration


def _start(port: int, extra: dict | None = None) -> subprocess.Popen:
    env = os.environ.copy()
    env["SEED_DEMO"] = "false"
    if extra:
        env.update(extra)
    log_dir = Path(tempfile.gettempdir())
    log_path = log_dir / f"sentinelops-api-{port}.log"
    log_file = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        cwd=str(ROOT),
    )
    proc._log = log_file  # type: ignore[attr-defined]
    deadline = time.time() + 45
    while time.time() < deadline:
        if proc.poll() is not None:
            log_file.flush()
            raise RuntimeError(open(log_path, encoding="utf-8").read()[-2000:])
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=1) as response:
                if response.status == 200:
                    return proc
        except Exception:
            time.sleep(0.4)
    proc.terminate()
    log_file.flush()
    raise RuntimeError(open(log_path, encoding="utf-8").read()[-2000:])


def _stop(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def _call(port: int, method: str, path: str, body: dict | None = None, cookie: str = "", csrf: str = "") -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    headers = {}
    if data is not None:
        headers["content-type"] = "application/json"
    if cookie:
        headers["cookie"] = cookie
    if csrf:
        headers["x-csrf-token"] = csrf
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/v1{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read().decode()
            payload = json.loads(raw) if raw else {}
            cookies = response.headers.get_all("Set-Cookie") or []
            payload["_cookies"] = cookies
            return response.status, payload
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        return exc.code, json.loads(raw) if raw else {}


def _cookie_header(set_cookies: list[str]) -> tuple[str, str]:
    pairs = []
    csrf = ""
    for item in set_cookies:
        pair = item.split(";", 1)[0]
        pairs.append(pair)
        if pair.startswith("so_csrf="):
            csrf = pair.split("=", 1)[1]
    return "; ".join(pairs), csrf


async def _wipe(user_id: str) -> None:
    dsn = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        user = uuid.UUID(user_id)
        org_id = await conn.fetchval("SELECT org_id FROM memberships WHERE user_id = $1", user)
        if org_id is not None:
            await conn.execute(
                "DELETE FROM incident_events WHERE incident_id IN (SELECT id FROM incidents WHERE org_id = $1)",
                org_id,
            )
            await conn.execute("DELETE FROM incidents WHERE org_id = $1", org_id)
            await conn.execute("DELETE FROM service_dependencies WHERE org_id = $1", org_id)
            await conn.execute("DELETE FROM runbooks WHERE org_id = $1", org_id)
            await conn.execute("DELETE FROM services WHERE org_id = $1", org_id)
            await conn.execute("DELETE FROM memberships WHERE org_id = $1", org_id)
            await conn.execute("DELETE FROM organizations WHERE id = $1", org_id)
        await conn.execute("DELETE FROM sessions WHERE user_id = $1", user)
        await conn.execute("DELETE FROM users WHERE id = $1", user)
    finally:
        await conn.close()


def _register(port: int, email: str) -> tuple[str, str, str]:
    status, payload = _call(
        port,
        "POST",
        "/auth/register",
        {"email": email, "name": "Rate Limit", "password": "RateLimit-Test-2026"},
    )
    assert status == 201, payload
    cookie, csrf = _cookie_header(payload.get("_cookies") or [])
    return cookie, csrf or payload["csrf_token"], payload["user"]["id"]


async def test_two_processes_share_one_organization_window():
    email = f"rl-{uuid.uuid4().hex[:8]}@example.com"
    other = f"rl-{uuid.uuid4().hex[:8]}@example.com"
    first = second = None
    user_ids: list[str] = []
    try:
        first = _start(PORT_A)
        second = _start(PORT_B)
        cookie, csrf, user_id = _register(PORT_A, email)
        user_ids.append(user_id)
        body = {"title": "Shared window", "description": "Two processes share this organization limit."}
        allowed = 0
        limited = None
        for index in range(61):
            port = PORT_A if index % 2 == 0 else PORT_B
            status, payload = _call(port, "POST", "/incidents", body, cookie, csrf)
            if status == 201:
                allowed += 1
            elif status == 429:
                limited = payload
                assert payload["error"]["code"] == "rate_limited"
                break
            else:
                raise AssertionError((status, payload))
        assert allowed == 60
        assert limited is not None
        other_cookie, other_csrf, other_id = _register(PORT_B, other)
        user_ids.append(other_id)
        status, payload = _call(PORT_A, "POST", "/incidents", body, other_cookie, other_csrf)
        assert status == 201, payload
    finally:
        _stop(first)
        _stop(second)
        for user_id in user_ids:
            await _wipe(user_id)


async def test_a_restarted_process_keeps_the_redis_window():
    email = f"rl-restart-{uuid.uuid4().hex[:8]}@example.com"
    proc = None
    user_id = ""
    try:
        proc = _start(PORT_A)
        cookie, csrf, user_id = _register(PORT_A, email)
        body = {"title": "Restart window", "description": "The shared counter must survive a process restart."}
        status, payload = _call(PORT_A, "POST", "/incidents", body, cookie, csrf)
        assert status == 201, payload
        _stop(proc)
        proc = _start(PORT_A)
        status, payload = _call(PORT_A, "POST", "/incidents", body, cookie, csrf)
        assert status == 201, payload
        limited = None
        for _ in range(60):
            status, payload = _call(PORT_A, "POST", "/incidents", body, cookie, csrf)
            if status == 429:
                limited = payload
                break
        assert limited is not None
        assert limited["error"]["code"] == "rate_limited"
    finally:
        _stop(proc)
        if user_id:
            await _wipe(user_id)


async def test_two_processes_do_not_share_a_memory_fallback():
    email = f"rl-down-{uuid.uuid4().hex[:8]}@example.com"
    first = second = None
    user_id = ""
    extra = {"REDIS_URL": "redis://127.0.0.1:6399/0", "INVESTIGATION_RATE_LIMIT": "1"}
    try:
        first = _start(PORT_A, extra)
        second = _start(PORT_B, extra)
        ready = _call(PORT_A, "GET", "/ready")
        assert ready[0] == 503
        assert ready[1]["rate_limit_backend"] == "memory"
        cookie, csrf, user_id = _register(PORT_A, email)
        body = {"title": "Local fallback", "description": "Each process keeps its own window when Redis is down."}
        assert _call(PORT_A, "POST", "/incidents", body, cookie, csrf)[0] == 201
        assert _call(PORT_A, "POST", "/incidents", body, cookie, csrf)[0] == 429
        assert _call(PORT_B, "POST", "/incidents", body, cookie, csrf)[0] == 201
        assert _call(PORT_B, "POST", "/incidents", body, cookie, csrf)[0] == 429
    finally:
        _stop(first)
        _stop(second)
        if user_id:
            await _wipe(user_id)
