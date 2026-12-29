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
permanently deletes all orphaned files to reclaim disk space.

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


def _get_storage_dir() -> Path:
    raw = os.environ.get("STORAGE_DIR", "./storage")
    storage_dir = Path(raw).resolve()
    if not storage_dir.exists():
        raise RuntimeError(
            f"STORAGE_DIR does not exist: {storage_dir}. "
            "Set the STORAGE_DIR environment variable to the correct path."
        )
    return storage_dir


# ---------------------------------------------------------------------------
# Core audit logic
# ---------------------------------------------------------------------------


async def audit_storage(clean_orphans: bool) -> None:
    db_url = _get_database_url()
    storage_dir = _get_storage_dir()

    engine = create_engine_for(db_url, echo=False)
    session_factory = async_sessionmaker(
        bind=engine, expire_on_commit=False, class_=AsyncSession
    )

    try:
        async with session_factory() as session:
            # ------------------------------------------------------------------ #
            # Load all registered file paths from the database
            # ------------------------------------------------------------------ #
            result = await session.execute(select(models.File.path))
            db_paths: set[Path] = {Path(row[0]).resolve() for row in result.all()}
    finally:
        await engine.dispose()

    logger.info(
        "Loaded %d file path(s) from the database.", len(db_paths)
    )

    # ---------------------------------------------------------------------- #
    # Recursively scan the storage directory.
    # Keep the original (non-resolved) path for each file so that if a symlink
    # is later deleted we remove the symlink itself rather than its target.
    # Any file whose resolved path escapes STORAGE_DIR (e.g. a symlink pointing
    # outside the tree) is skipped with a warning.
    # ---------------------------------------------------------------------- #
    disk_resolved_to_orig: dict[Path, Path] = {}
    for p in storage_dir.rglob("*"):
        if not p.is_file():
            continue
        resolved = p.resolve()
        try:
            resolved.relative_to(storage_dir)
        except ValueError:
            logger.warning(
                "Skipping file outside storage root (symlink target?): %s -> %s",
                p,
                resolved,
            )
            continue
        disk_resolved_to_orig[resolved] = p

    disk_paths_resolved: set[Path] = set(disk_resolved_to_orig.keys())

    logger.info(
        "Found %d file(s) on disk under %s.", len(disk_paths_resolved), storage_dir
    )

    # ---------------------------------------------------------------------- #
    # Cross-reference
    # ---------------------------------------------------------------------- #
    missing_from_disk = db_paths - disk_paths_resolved
    orphaned_resolved = disk_paths_resolved - db_paths

    if missing_from_disk:
        for path in sorted(missing_from_disk):
            logger.error(
                "DB entry has no corresponding file on disk: %s", path
            )
    else:
        logger.info("No missing files detected (all DB entries exist on disk).")

    if orphaned_resolved:
        for resolved in sorted(orphaned_resolved):
            logger.warning(
                "Orphaned file (no DB entry): %s", disk_resolved_to_orig[resolved]
            )
    else:
        logger.info("No orphaned files detected (all disk files are registered in DB).")

    logger.info(
        "Audit summary — missing from disk: %d | orphaned on disk: %d",
        len(missing_from_disk),
        len(orphaned_resolved),
    )

    # ---------------------------------------------------------------------- #
    # Optional interactive cleanup of orphaned files
    # ---------------------------------------------------------------------- #
    if clean_orphans and orphaned_resolved:
        print()
        answer = input(
            f"Are you sure you want to permanently delete "
            f"{len(orphaned_resolved)} orphaned file(s)? [yes/no]: "
        ).strip().lower()

        if answer != "yes":
            logger.info("Cleanup aborted by operator. No files were deleted.")
            return

        deleted = 0
        for resolved in sorted(orphaned_resolved):
            orig_path = disk_resolved_to_orig[resolved]
            try:
                orig_path.unlink()
                deleted += 1
                logger.info("Deleted orphaned file: %s", orig_path)
            except OSError as exc:
                logger.error("Could not delete %s: %s", orig_path, exc)

        logger.info("Deleted %d orphaned file(s).", deleted)

    elif clean_orphans and not orphaned_resolved:
        logger.info("--clean-orphans flag set, but no orphaned files to remove.")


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
            "Interactively delete disk files that have no database entry, "
            "reclaiming NVMe space."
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
