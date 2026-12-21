"""Database access: async SQLAlchemy engine and session handling."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from folianto.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    """Return the process-wide async engine (created lazily on first use)."""
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request. Endpoints that write commit explicitly."""
    async with get_sessionmaker()() as session:
        yield session


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """A session in one transaction, for code outside requests (jobs, commands)."""
    async with get_sessionmaker()() as session, session.begin():
        yield session


async def server_version(session: AsyncSession) -> str:
    """Return the PostgreSQL server version string, e.g. ``"18.1"``."""
    result = await session.execute(text("SHOW server_version"))
    return str(result.scalar_one())
