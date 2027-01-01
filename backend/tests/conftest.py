"""Shared fixtures.

Unit tests run without a database. Tests that use the ``db``, ``client`` or ``admin_client``
fixtures need PostgreSQL: set ``FOLIANTO_TEST_DATABASE_URL`` (the database is wiped!),
otherwise they are skipped.
"""

import os
from collections.abc import AsyncIterator, Iterator

import httpx2 as httpx
import pytest
from procrastinate import testing
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, jobs
from folianto import db as db_module
from folianto.api.v1 import session as api_session
from folianto.app import create_app
from folianto.cli import alembic_config
from folianto.config import Settings, get_settings
from folianto.models import Group, User
from tests.helpers import ADMIN_PASSWORD, USER_PASSWORD, login

TEST_DATABASE_URL = os.environ.get("FOLIANTO_TEST_DATABASE_URL")


def _clear_caches() -> None:
    get_settings.cache_clear()
    db_module.get_engine.cache_clear()
    db_module.get_sessionmaker.cache_clear()


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Ignore the developer's environment, .env and configuration file for every test."""
    for name in list(os.environ):
        if name.startswith("FOLIANTO_") and name != "FOLIANTO_TEST_DATABASE_URL":
            monkeypatch.delenv(name)
    monkeypatch.setenv("FOLIANTO_CONFIG_FILE", os.devnull + ".missing")
    monkeypatch.delenv("STATE_DIRECTORY", raising=False)
    monkeypatch.chdir(os.path.dirname(__file__))
    monkeypatch.setattr(api_session, "MIN_REFUSAL_SECONDS", 0.0)  # do not wait in tests
    _clear_caches()
    yield
    _clear_caches()


@pytest.fixture(scope="session")
def database_url() -> str:
    """URL of a freshly migrated test database (once per test run)."""
    if not TEST_DATABASE_URL:
        pytest.skip("FOLIANTO_TEST_DATABASE_URL not set")
    from alembic import command

    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    engine.dispose()
    command.upgrade(alembic_config(Settings(database_url=TEST_DATABASE_URL)), "head")
    return TEST_DATABASE_URL


@pytest.fixture
async def db(database_url: str, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """A session on the empty test database; the application uses the same database."""
    monkeypatch.setenv("FOLIANTO_DATABASE_URL", database_url)
    _clear_caches()
    engine = db_module.get_engine()
    async with engine.begin() as connection:
        tables = (
            await connection.execute(
                text(
                    "SELECT string_agg(quote_ident(tablename), ', ') FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
                )
            )
        ).scalar_one()
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    async with db_module.get_sessionmaker()() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def queue() -> Iterator[testing.InMemoryConnector]:
    """Jobs are recorded in memory instead of PostgreSQL."""
    connector = testing.InMemoryConnector()
    with jobs.app.replace_connector(connector):
        yield connector


@pytest.fixture
async def client(
    db: AsyncSession, queue: testing.InMemoryConnector
) -> AsyncIterator[httpx.AsyncClient]:
    """An HTTP client for the application on the test database, not logged in."""
    async with (
        jobs.app.open_async(),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(get_settings())),
            base_url="http://testserver",
        ) as http,
    ):
        yield http


@pytest.fixture
async def admin(db: AsyncSession) -> User:
    user = await accounts.complete_setup(db, "admin", ADMIN_PASSWORD, "Admin")
    await db.commit()
    return user


@pytest.fixture
async def reader(db: AsyncSession) -> User:
    """A normal user in the group "readers"."""
    group = Group(name="readers", description="")
    db.add(group)
    user = await accounts.create_user(db, "reader", USER_PASSWORD, "Reader", groups=[group])
    await db.commit()
    return user


@pytest.fixture
async def admin_client(client: httpx.AsyncClient, admin: User) -> httpx.AsyncClient:
    await login(client, "admin", ADMIN_PASSWORD)
    return client
