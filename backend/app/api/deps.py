"""Request dependencies: session auth and CSRF."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import AuthError, ForbiddenError
from app.models import Membership, Session, User
from app.security import hash_token

SESSION_COOKIE = "so_session"
CSRF_COOKIE = "so_csrf"


@dataclass
class Principal:
    user: User
    org_id: uuid.UUID
    role: str
    session: Session


async def get_db(session: AsyncSession = Depends(get_session)) -> AsyncSession:
    return session


async def _load_principal(request: Request, session: AsyncSession) -> Principal:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        raise AuthError()
    stored = await session.scalar(select(Session).where(Session.token_hash == hash_token(raw)))
    if stored is None or stored.expires_at < datetime.now(UTC):
        raise AuthError("Session expired")
    user = await session.get(User, stored.user_id)
    membership = await session.scalar(select(Membership).where(Membership.user_id == stored.user_id))
    if user is None or membership is None:
        raise AuthError()
    return Principal(user=user, org_id=membership.org_id, role=membership.role, session=stored)


async def get_principal(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> Principal:
    return await _load_principal(request, session)


async def get_stream_db(session: AsyncSession = Depends(get_session, scope="function")) -> AsyncSession:
    """Close before a StreamingResponse is iterated.

    Yield dependencies default to request scope, which stays open until the
    response finishes. Function scope exits when the endpoint returns, so the
    one production connection is free before the SSE body runs.
    """
    return session


async def get_stream_principal(
    request: Request,
    session: AsyncSession = Depends(get_stream_db),
) -> Principal:
    return await _load_principal(request, session)


async def require_csrf(request: Request, principal: Principal = Depends(get_principal)) -> Principal:
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        cookie = request.cookies.get(CSRF_COOKIE, "")
        header = request.headers.get("x-csrf-token", "")
        if not cookie or not header or not secrets.compare_digest(cookie, header):
            raise ForbiddenError("CSRF token missing or mismatched")
    return principal
