"""
Database module providing the SQLAlchemy async engine and session maker.

SQLite (``sqlite+aiosqlite``) is the default backend and needs no server;
PostgreSQL (``postgresql+asyncpg``) is fully supported through
``DATABASE_URL``.  Use :func:`create_engine_for` everywhere an engine is
needed, so every connection gets the same set-up.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base

from config import get_settings

Base = declarative_base()

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def _sqlite_file(url: str) -> Path | None:
    """Return the database file of a SQLite URL, or None (memory / not SQLite)."""
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return None
    database = parsed.database
    if not database or database == ":memory:" or database.startswith("file:"):
        return None
    return Path(database)


def create_engine_for(url: str, **kwargs) -> AsyncEngine:
    """Create an async engine for ``url`` with the platform's connection set-up.

    SQLite: creates the database file's parent directory, and turns on
    foreign keys (so ``ON DELETE CASCADE`` / ``SET NULL`` behave as on
    PostgreSQL) and WAL journalling (readers do not block the writer) on
    every connection.
    """
    db_file = _sqlite_file(url)
    if make_url(url).get_backend_name() == "sqlite":
        if db_file is not None:
            db_file.parent.mkdir(parents=True, exist_ok=True)
        engine = create_async_engine(url, **kwargs)

        @event.listens_for(engine.sync_engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            if db_file is not None:
                cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

        return engine
    kwargs.setdefault("pool_pre_ping", True)
    return create_async_engine(url, **kwargs)


def init_engine() -> None:
    """Initialise the async engine and sessionmaker if not already initialised."""
    global _engine, _sessionmaker
    if _engine is None:
        settings = get_settings()
        _engine = create_engine_for(settings.database_url, echo=False)
        _sessionmaker = async_sessionmaker(
            bind=_engine,
            expire_on_commit=False,
            class_=AsyncSession,
        )


def get_engine() -> AsyncEngine:
    if _engine is None:
        init_engine()
    assert _engine is not None
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    if _sessionmaker is None:
        init_engine()
    assert _sessionmaker is not None
    return _sessionmaker


async def get_session() -> AsyncSession:
    """Async session dependency for FastAPI routes."""
    maker = get_sessionmaker()
    async with maker() as session:
        yield session
