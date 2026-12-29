"""Shared test fixtures."""

import os

# Tests never read a developer's .env files (infra/.env, apps/api/.env): they
# run on the defaults plus what each test sets.  Must be set before config
# is imported.
os.environ.setdefault("ENV_FILE", "")

import asyncio
import os
import sys
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from database import Base, create_engine_for, get_session
from main import app

# StaticPool ensures all sessions share the same in-memory SQLite connection,
# preventing "table not found" errors when tests create tables in one connection
# and query them in another.
#
# TEST_DATABASE_URL selects another backend (CI runs the suite on PostgreSQL
# too).  Unset, the suite runs on in-memory SQLite and needs nothing else.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or "sqlite+aiosqlite:///:memory:"
IS_SQLITE = TEST_DATABASE_URL.startswith("sqlite")


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def engine():
    # create_engine_for applies the app's connection set-up (SQLite: foreign keys on).
    if IS_SQLITE:
        eng = create_engine_for(
            TEST_DATABASE_URL,
            echo=False,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    else:
        eng = create_engine_for(TEST_DATABASE_URL, echo=False)
    async with eng.begin() as conn:
        if not IS_SQLITE:
            # A real server keeps tables between runs: start from empty.  Drop
            # what the database holds, not only what these models know (a run
            # with other packs may have left pack tables that reference ours).
            def _drop_everything(sync_conn):
                existing = MetaData()
                existing.reflect(sync_conn)
                existing.drop_all(sync_conn)

            await conn.run_sync(_drop_everything)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def db_session(engine) -> AsyncGenerator[AsyncSession, None]:
    maker = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)
    async with maker() as s:
        yield s


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_session():
        yield db_session

    app.dependency_overrides[get_session] = override_get_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Admin access
# ---------------------------------------------------------------------------

ADMIN_TEST_KEY = "test-admin-key"


@pytest.fixture
def admin_key(monkeypatch):
    """Configure ADMIN_API_KEY on the server for the duration of one test."""
    from config import get_settings

    monkeypatch.setenv("ADMIN_API_KEY", ADMIN_TEST_KEY)
    get_settings.cache_clear()
    yield ADMIN_TEST_KEY
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    get_settings.cache_clear()


@pytest_asyncio.fixture
async def admin_client(admin_key, client: AsyncClient) -> AsyncGenerator[AsyncClient, None]:
    """A client that sends the right admin bearer token, through the real check."""
    client.headers["Authorization"] = f"Bearer {admin_key}"
    yield client
