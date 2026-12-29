"""
FastAPI application entry point.

This module only sets up the app: the database migrations at start-up and the
routers.  Endpoints live in ``routers/`` (one module per area); shared
dependencies (pagination, the admin check) in ``deps.py``.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

import db_migrate
import packkit
from deps import ADMIN_USER, get_paginated_query, require_admin_key
from routers import (
    audit_logs,
    curation,
    datasets,
    files,
    health,
    manifest,
    matrix,
    packs,
    records,
    search,
    studies,
    trajectory,
)

# Re-exported for callers that import them from main (tests override
# require_admin_key through app.dependency_overrides).
__all__ = ["ADMIN_USER", "app", "get_paginated_query", "require_admin_key"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Bring the database schema up to date before serving requests."""
    from config import get_settings

    settings = get_settings()
    if settings.auto_migrate:
        await asyncio.to_thread(db_migrate.upgrade_head, settings.database_url)
    yield


app = FastAPI(title="Bioinformatics Platform API", version="0.1.0", lifespan=lifespan)

for _module in (
    studies,
    datasets,
    records,
    matrix,
    files,
    search,
    health,
    trajectory,
    curation,
    audit_logs,
    packs,
    manifest,
):
    app.include_router(_module.router)

# Routers contributed by the enabled packs.
for _pack_router in packkit.routers():
    app.include_router(_pack_router)
