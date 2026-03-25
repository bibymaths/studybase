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
    # PostgreSQL connection string (asyncpg driver)
    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/bioinfo"
    )
    # Local path for storing files when S3 is not configured
    storage_dir: str = "./storage"
    # Secret token required for all /admin/* endpoints.  Set via ADMIN_API_KEY
    # environment variable.  When not set, admin endpoints always return 403.
    admin_api_key: str | None = None
    # S3/MinIO configuration (optional)
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_bucket_name: str | None = None

    model_config = {"env_file": ".env"}


@lru_cache
def get_settings() -> Settings:
    """Load settings with caching."""
    return Settings()
