"""Async SQLAlchemy session factory."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _engine():
    settings = get_settings()
    # One SQLAlchemy connection per serverless instance. Local Compose keeps a small pool.
    # Session advisory locks and the LangGraph checkpointer do not use this engine.
    serverless = settings.app_env == "production"
    pooled = bool(settings.database_url_pooled)
    return create_async_engine(
        settings.engine_async_url,
        pool_pre_ping=True,
        pool_size=1 if serverless else 5,
        max_overflow=0 if serverless else 10,
        connect_args={"statement_cache_size": 0} if pooled else {},
    )


engine = _engine()
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
