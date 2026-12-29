"""
Configuration module for the bioinformatics API.

This module centralises environment variables and default settings used
throughout the application. Database credentials, object storage
configuration and paths to local storage can be modified here or via
environment variables.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database connection string (SQLAlchemy async URL).
    #   SQLite (default, no server needed): sqlite+aiosqlite:///./data/app.db
    #   PostgreSQL (install the "postgres" extra):
    #     postgresql+asyncpg://user:password@host:5432/dbname
    # A relative SQLite path is resolved from the working directory.
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    # Run "alembic upgrade heads" when the API starts.  Turn off when migrations
    # are applied separately (python db_migrate.py upgrade heads).
    auto_migrate: bool = True
    # Data-type packs to switch on: "all", "none", or a comma-separated list of
    # names (rnaseq, ptm, timeseries, or your own; see docs/packs.md).
    packs: str = "all"
    # Local directory for uploaded and derived files (the default storage).
    storage_dir: str = "./storage"
    # Secret token required for all /admin/* endpoints.  Set via ADMIN_API_KEY
    # environment variable.  When not set, admin endpoints always return 403.
    admin_api_key: str | None = None
    # S3/MinIO configuration (optional; not used by any code path yet, see #47)
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_bucket_name: str | None = None

    model_config = {"env_file": ".env"}


@lru_cache
def get_settings() -> Settings:
    """Load settings with caching."""
    return Settings()
