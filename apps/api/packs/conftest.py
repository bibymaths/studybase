"""Fixtures for pack tests: the core fixtures, plus a migration helper."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect

from tests.conftest import *  # noqa: F403  (client, db_session, admin_client, ...)


@pytest.fixture
def migrate(tmp_path):
    """Migrate a fresh SQLite file with the core and the given packs only.

    Returns the set of tables it ends up with.
    """
    from alembic import command
    from database import create_engine_for
    from db_migrate import alembic_config, upgrade_head

    async def run(packs, target: str = "heads") -> set[str]:
        url = f"sqlite+aiosqlite:///{tmp_path / 'pack.db'}"
        import asyncio

        if target == "heads":
            await asyncio.to_thread(upgrade_head, url, packs)
        else:
            await asyncio.to_thread(command.upgrade, alembic_config(url), target)
        engine = create_engine_for(url)
        try:
            async with engine.connect() as conn:
                return set(await conn.run_sync(lambda c: inspect(c).get_table_names()))
        finally:
            await engine.dispose()

    return run
