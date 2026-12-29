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
from fastapi.middleware.cors import CORSMiddleware

import auth
import db_migrate
import packkit
from config import Settings, get_settings
from database import get_sessionmaker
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
    users,
)
from routers import auth as auth_routes

# Re-exported for callers that import them from main (tests override
# require_admin_key through app.dependency_overrides).
__all__ = ["ADMIN_USER", "app", "get_paginated_query", "require_admin_key"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Check the settings, then bring the database schema up to date."""
    settings = get_settings()
    problems = settings.production_problems()
    if problems:
        raise RuntimeError(
            "Refusing to start in production: " + "; ".join(problems) + ". See infra/.env.example."
        )
    if settings.auto_migrate:
        await asyncio.to_thread(db_migrate.upgrade_head, settings.database_url)
        # jwt mode: create the first admin from ADMIN_USERNAME / ADMIN_PASSWORD.
        async with get_sessionmaker()() as session:
            await auth.ensure_admin(session, settings)
    yield


def build_app(settings: Settings) -> FastAPI:
    """The API for ``settings``: title, CORS, the core routers and the packs' routers."""
    application = FastAPI(title=f"{settings.project_name} API", version="0.1.0", lifespan=lifespan)
    origins = settings.cors_origin_list()
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    for module in (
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
        auth_routes,
        users,
    ):
        application.include_router(module.router)
    # Routers contributed by the enabled packs.
    for pack_router in packkit.routers():
        application.include_router(pack_router)
    return application


app = build_app(get_settings())
