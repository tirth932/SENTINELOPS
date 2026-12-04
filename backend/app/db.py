"""Async SQLAlchemy session factory."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _engine():
    settings = get_settings()
    # One connection per serverless instance. Local Compose keeps a small pool.
    serverless = settings.app_env == "production"
    return create_async_engine(
        settings.async_database_url,
        pool_pre_ping=True,
        pool_size=1 if serverless else 5,
        max_overflow=0 if serverless else 10,
    )


engine = _engine()
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
