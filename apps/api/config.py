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
    # Where ingested files are kept: local (STORAGE_DIR) or s3 (S3 / MinIO,
    # the S3_* settings below; install the "s3" extra).
    storage_backend: Literal["local", "s3"] = "local"
    # Local directory for ingested files (STORAGE_BACKEND=local).
    storage_dir: str = "./storage"
    # Who may write (see docs/deployment.md#authentication), as in platform-template:
    #   jwt (default): users with passwords (users table); POST /auth/login
    #       issues a JSON Web Token.  Roles: viewer < curator < admin.
    #   single-user: one admin, ADMIN_USERNAME / ADMIN_PASSWORD below.
    #   none: no login; only requests from this machine are accepted (local
    #       use only; refused in production).
    auth_mode: Literal["none", "single-user", "jwt"] = "jwt"
    # Secret that signs the tokens (32+ characters; required in production).
    # Unset in development: a random one per process (logins end on restart).
    jwt_secret: str | None = None
    # How long a login lasts, in minutes.
    jwt_expire_minutes: int = Field(480, gt=0)
    # single-user: the one admin.  jwt: the first admin, created at start-up
    # when no user of that name exists.
    admin_username: str | None = None
    admin_password: str | None = None
    # Optional service token with the admin role in every auth mode, for scripts
    # and automation (Authorization: Bearer <key>); 32+ characters in production.
    admin_api_key: str | None = None
    # Browser origins allowed to call the API directly, comma-separated (e.g.
    # https://catalogue.example.org).  Empty: no CORS headers; the web app
    # calls the API from its server.  "*" is refused in production.
    cors_origins: str = ""
    # A dataset whose matrix has more than this percentage of missing values is
    # flagged for curator review after ingest.
    qc_missing_threshold_pct: float = Field(50.0, ge=0, le=100)
    # STORAGE_BACKEND=s3.  S3_ENDPOINT_URL for MinIO (e.g. http://localhost:9000);
    # unset for AWS.  Credentials may also come from the usual AWS settings.
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_bucket_name: str | None = None
    s3_region: str | None = None
    # Key prefix inside the bucket, e.g. a deployment name.
    s3_prefix: str = ""

    model_config = SettingsConfigDict(env_file=env_files(), extra="ignore")

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def production_problems(self) -> list[str]:
        """What production mode needs and is missing (empty in development)."""
        if self.environment != "production":
            return []
        problems = []
        if self.auth_mode == "none":
            problems.append("AUTH_MODE is none: use jwt or single-user in production")
        if self.auth_mode in {"jwt", "single-user"} and len(self.jwt_secret or "") < 32:
            problems.append("JWT_SECRET is not set or shorter than 32 characters")
        if self.auth_mode == "single-user" and (
            not self.admin_username or len(self.admin_password or "") < 12
        ):
            problems.append(
                "ADMIN_USERNAME and ADMIN_PASSWORD (12+ characters) are needed for single-user"
            )
        if self.admin_api_key is not None and len(self.admin_api_key) < 32:
            problems.append("ADMIN_API_KEY is shorter than 32 characters")
        if "*" in self.cors_origin_list():
            problems.append("CORS_ORIGINS is '*': list the allowed origins instead")
        return problems


@lru_cache
def get_settings() -> Settings:
    """Load settings with caching."""
    return Settings()
