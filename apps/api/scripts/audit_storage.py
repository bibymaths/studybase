"""
Storage orphan sweeper.

Usage::

    python audit_storage.py [--clean-orphans]

The script cross-references the filesystem against the database:

  - Queries the ``files`` table for all registered file paths.
  - Recursively scans ``STORAGE_DIR`` for every file on disk.
  - Logs ERROR for database entries whose files are missing from disk.
  - Logs WARNING for disk files that have no corresponding database entry
    (orphans).

With ``--clean-orphans``, prompts the operator for confirmation, then
permanently deletes the orphaned objects.

Exit codes:
  0 - success (audit completed)
  1 - configuration / runtime error
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Allow running from the scripts/ subdirectory or directly from apps/api/
_API_DIR = Path(__file__).resolve().parent.parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

import models  # noqa: E402 (needs the sys.path entry above)
import storage  # noqa: E402 (needs the sys.path entry above)
from config import get_settings  # noqa: E402 (needs the sys.path entry above)
from database import create_engine_for  # noqa: E402 (needs the sys.path entry above)

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("audit_storage")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_database_url() -> str:
    """DATABASE_URL from the environment or .env, else the API's default (SQLite)."""
    return os.environ.get("DATABASE_URL") or get_settings().database_url


# ---------------------------------------------------------------------------
# Core audit logic
# ---------------------------------------------------------------------------


def _key_for(raw_path: str, store: storage.Storage) -> str | None:
    """The storage key of a files.path value, or None when it is outside storage.

    Rows from before #47 hold an absolute path; one inside STORAGE_DIR maps to
    its key, one elsewhere is not managed by the storage (and never deleted).
    """
    path = Path(raw_path)
    if not path.is_absolute():
        return raw_path
    if isinstance(store, storage.LocalStorage):
        try:
            return path.resolve().relative_to(store.root).as_posix()
        except ValueError:
            return None
    return None


async def audit_storage(clean_orphans: bool) -> None:
    db_url = _get_database_url()
    store = storage.get_storage()

    engine = create_engine_for(db_url, echo=False)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)
    try:
        async with session_factory() as session:
            result = await session.execute(select(models.File.path))
            db_rows = [row[0] for row in result.all()]
    finally:
        await engine.dispose()

    registered: set[str] = set()
    outside: list[str] = []
    for raw in db_rows:
        key = _key_for(raw, store)
        if key is None:
            outside.append(raw)
        else:
            registered.add(key)
    stored = set(store.keys())
    logger.info("Loaded %d file record(s); %d object(s) in storage.", len(db_rows), len(stored))

    for raw in sorted(outside):
        exists = Path(raw).is_file()
        logger.warning(
            "File record outside storage (not managed%s): %s",
            "" if exists else ", and missing",
            raw,
        )

    missing = sorted(registered - stored)
    orphans = sorted(stored - registered)
    for key in missing:
        logger.error("File record has nothing in storage: %s", key)
    if not missing:
        logger.info("No missing files: every record is in storage.")
    for key in orphans:
        logger.warning("Orphaned object (no file record): %s", key)
    if not orphans:
        logger.info("No orphaned objects in storage.")
    logger.info(
        "Audit summary — missing from storage: %d | orphaned in storage: %d | outside storage: %d",
        len(missing),
        len(orphans),
        len(outside),
    )

    if not clean_orphans:
        if orphans:
            logger.info("Dry run: nothing deleted (use --clean-orphans to remove orphans).")
        return
    if not orphans:
        logger.info("--clean-orphans flag set, but no orphaned objects to remove.")
        return
    print()
    answer = (
        input(
            f"Are you sure you want to permanently delete {len(orphans)} orphaned object(s)? "
            "[yes/no]: "
        )
        .strip()
        .lower()
    )
    if answer != "yes":
        logger.info("Cleanup aborted by operator. Nothing was deleted.")
        return
    deleted = 0
    for key in orphans:
        try:
            store.delete(key)
            deleted += 1
            logger.info("Deleted orphaned object: %s", key)
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not delete %s: %s", key, exc)
    logger.info("Deleted %d orphaned object(s).", deleted)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Audit storage: cross-reference database file entries against the "
            "filesystem and optionally delete orphaned files."
        )
    )
    parser.add_argument(
        "--clean-orphans",
        action="store_true",
        help=(
            "Interactively delete disk files that have no database entry, reclaiming NVMe space."
        ),
    )
    args = parser.parse_args()

    try:
        asyncio.run(audit_storage(args.clean_orphans))
    except RuntimeError as exc:
        logger.error("%s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
