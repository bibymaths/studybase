"""Shared test fixtures."""
import asyncio
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from database import Base, get_session
from main import app

# StaticPool ensures all sessions share the same in-memory SQLite connection,
# preventing "table not found" errors when tests create tables in one connection
# and query them in another.
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def engine():
    eng = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with eng.begin() as conn:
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
