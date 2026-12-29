"""
One schema source: the models, with Alembic migrations (#35).

* migrating the core and the enabled packs builds exactly the schema the models describe.
* Migrations go down and up again.
* ``packages/db/schema.sql`` is generated from the migrations, not edited.

The migration tests run on a temporary SQLite file.  Set
MIGRATION_TEST_DATABASE_URL to an empty database to run them on another
backend (CI does this for PostgreSQL).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import inspect

API_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = API_DIR.parent.parent


@pytest.fixture
def migration_url(tmp_path) -> str:
    return os.environ.get("MIGRATION_TEST_DATABASE_URL") or (
        f"sqlite+aiosqlite:///{tmp_path / 'migrations.db'}"
    )


async def _diffs(url: str) -> list:
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    import models  # noqa: F401  (registers every table)
    from database import Base, create_engine_for
    from db_migrate import include_object

    engine = create_engine_for(url)
    try:
        async with engine.connect() as conn:

            def compare(sync_conn):
                ctx = MigrationContext.configure(
                    sync_conn,
                    opts={
                        "compare_type": True,
                        "compare_server_default": True,
                        "include_object": include_object,
                    },
                )
                return compare_metadata(ctx, Base.metadata)

            return await conn.run_sync(compare)
    finally:
        await engine.dispose()


async def _tables(url: str) -> set[str]:
    from database import create_engine_for

    engine = create_engine_for(url)
    try:
        async with engine.connect() as conn:
            return set(await conn.run_sync(lambda c: inspect(c).get_table_names()))
    finally:
        await engine.dispose()


def _upgrade(url: str) -> None:
    """Migrate the core and the enabled packs, as the API does at start-up."""
    import db_migrate

    db_migrate.upgrade_head(url)


def _alembic(url: str, *args: str) -> None:
    import db_migrate

    db_migrate.run(url, *args)


async def test_upgrade_head_matches_models(migration_url):
    _upgrade(migration_url)
    try:
        assert await _diffs(migration_url) == []
    finally:
        _alembic(migration_url, "downgrade", "base")


async def test_downgrade_then_upgrade(migration_url):
    _upgrade(migration_url)
    _alembic(migration_url, "downgrade", "base")
    assert await _tables(migration_url) <= {"alembic_version"}
    _upgrade(migration_url)
    try:
        assert "studies" in await _tables(migration_url)
    finally:
        _alembic(migration_url, "downgrade", "base")


async def test_app_startup_migrates_the_configured_database(tmp_path, monkeypatch):
    """A fresh SQLite file gets its tables when the API starts."""
    import database
    from config import get_settings
    from main import app

    db_file = tmp_path / "fresh" / "app.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file}")
    get_settings.cache_clear()
    monkeypatch.setattr(database, "_engine", None)
    monkeypatch.setattr(database, "_sessionmaker", None)
    try:
        async with app.router.lifespan_context(app):
            pass
        assert "studies" in await _tables(f"sqlite+aiosqlite:///{db_file}")
    finally:
        if database._engine is not None:
            await database._engine.dispose()
        get_settings.cache_clear()


def test_schema_sql_is_generated_from_migrations():
    proc = subprocess.run(
        [sys.executable, str(API_DIR / "scripts" / "dump_schema.py"), "--check"],
        cwd=REPO_DIR,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
