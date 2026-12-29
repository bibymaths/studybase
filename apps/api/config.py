"""
Configuration of the API: every setting comes from the environment or a .env
file, with the defaults below.

Files read, later ones winning: ``infra/.env`` (the one place for a
deployment's settings, shared with the web app; see ``infra/.env.example``),
then ``apps/api/.env``.  ``ENV_FILE`` overrides the list: paths separated by
the OS path separator, or empty for none (the test suite uses that).
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parent
REPO_DIR = API_DIR.parent.parent


def env_files() -> tuple[Path, ...] | None:
    if "ENV_FILE" in os.environ:
        paths = tuple(Path(p) for p in os.environ["ENV_FILE"].split(os.pathsep) if p)
        return paths or None
    return (REPO_DIR / "infra" / ".env", API_DIR / ".env")


class Settings(BaseSettings):
    # development (default) or production.  In production the API refuses to
    # start while a required setting is missing (see production_problems()).
    environment: Literal["development", "production"] = "development"
    # Name shown in the API docs (the web app reads PROJECT_NAME too).
    project_name: str = "Studybase"
    # Database connection string (SQLAlchemy async URL).
    #   SQLite (default, no server needed): sqlite+aiosqlite:///./data/app.db
    #   PostgreSQL (install the "postgres" extra):
    #     postgresql+asyncpg://user:password@host:5432/dbname
    # A relative SQLite path is resolved from the working directory.
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    # Run the migrations (core and enabled packs) when the API starts.  Turn off
    # when migrations are applied separately (python db_migrate.py).
    auto_migrate: bool = True
    # Data-type packs to switch on: "all", "none", or a comma-separated list of
    # names (see docs/packs.md).
    packs: str = "all"
    # Local directory for uploaded and derived files (the default storage).
    storage_dir: str = "./storage"
    # Bearer token for writes, /admin/* and /audit-logs.  Unset, those
    # endpoints answer 403; required in production.
    admin_api_key: str | None = None
    # Browser origins allowed to call the API directly, comma-separated (e.g.
    # https://catalogue.example.org).  Empty: no CORS headers; the web app
    # calls the API from its server.  "*" is refused in production.
    cors_origins: str = ""
    # A dataset whose matrix has more than this percentage of missing values is
    # flagged for curator review after ingest.
    qc_missing_threshold_pct: float = Field(50.0, ge=0, le=100)
    # S3/MinIO configuration (optional; not used by any code path yet, see #47)
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_bucket_name: str | None = None

    model_config = SettingsConfigDict(env_file=env_files(), extra="ignore")

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def production_problems(self) -> list[str]:
        """What production mode needs and is missing (empty in development)."""
        if self.environment != "production":
            return []
        problems = []
        if not self.admin_api_key:
            problems.append("ADMIN_API_KEY is not set: writes and admin endpoints need it")
        elif len(self.admin_api_key) < 32:
            problems.append("ADMIN_API_KEY is shorter than 32 characters")
        if "*" in self.cors_origin_list():
            problems.append("CORS_ORIGINS is '*': list the allowed origins instead")
        return problems


@lru_cache
def get_settings() -> Settings:
    """Load settings with caching."""
    return Settings()
