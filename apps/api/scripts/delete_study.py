"""
Surgical study deletion pipeline.

Usage::

    python delete_study.py <study_id>

The script prints the Study title, asks the operator to confirm by typing the
exact study_id, then:

  Phase 1 — Database: queries the File table for physical file paths via a
  targeted join, deletes the Study record inside an async transaction (the
  database's ON DELETE CASCADE foreign keys remove related Datasets, Samples,
  Features, Measurements, and Files), and commits.

  Phase 2 — File System: only if the commit succeeds, deletes the physical
  files and staging folder using pathlib.  Only files whose resolved path
  falls within STORAGE_DIR are deleted; any unexpected path is skipped with
  an error log.  Already-missing files are logged as warnings.

Exit codes:
  0 - success
  1 - validation / user-abort error
  2 - database error (transaction rolled back)
"""
from __future__ import annotations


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
logger = logging.getLogger("delete_study")


# ---------------------------------------------------------------------------
# Helper: read database URL from environment
# ---------------------------------------------------------------------------


def _get_database_url() -> str:
    """DATABASE_URL from the environment or .env, else the API's default (SQLite)."""
    return os.environ.get("DATABASE_URL") or get_settings().database_url


def _get_storage_dir() -> Path:
    raw = os.environ.get("STORAGE_DIR", "./storage")
    return Path(raw).resolve()


# ---------------------------------------------------------------------------
# Core deletion logic
# ---------------------------------------------------------------------------


async def delete_study(study_id: int) -> None:
    storage_dir = _get_storage_dir()
    db_url = _get_database_url()
    engine = create_engine_for(db_url, echo=False)
    session_factory = async_sessionmaker(
        bind=engine, expire_on_commit=False, class_=AsyncSession
    )

    file_paths: list[Path] = []
    staging_dirs: set[Path] = set()
    study_name: str = ""

    try:
        async with session_factory() as session:
            # ------------------------------------------------------------------ #
            # Look up the study (name only — lightweight query)
            # ------------------------------------------------------------------ #
            stmt = select(models.Study).where(models.Study.id == study_id)
            result = await session.execute(stmt)
            study = result.scalar_one_or_none()

            if study is None:
                logger.error("Study with id=%d not found in the database.", study_id)
                sys.exit(1)

            study_name = study.name

            # ------------------------------------------------------------------ #
            # Defensive confirmation prompt
            # ------------------------------------------------------------------ #
            print("\nStudy found:")
            print(f"  ID    : {study.id}")
            print(f"  Title : {study_name}")
            print()
            print(
                "⚠️  This will permanently delete the study and ALL associated data "
                "(datasets, samples, features, measurements, files)."
            )
            print()
            confirmation = input(
                f"To confirm, type the exact study_id ({study_id}): "
            ).strip()

            if confirmation != str(study_id):
                logger.info(
                    "Confirmation mismatch — aborting. No data was modified."
                )
                sys.exit(1)

            # ------------------------------------------------------------------ #
            # Collect physical file paths via a targeted join (avoids loading
            # the full object graph for large studies)
            # ------------------------------------------------------------------ #
            path_stmt = (
                select(models.File.path)
                .join(models.Dataset, models.File.dataset_id == models.Dataset.id)
                .where(models.Dataset.study_id == study_id)
            )
            path_result = await session.execute(path_stmt)
            for (raw_path,) in path_result.all():
                p = Path(raw_path)
                file_paths.append(p)
                staging_dirs.add(p.parent)

            # ------------------------------------------------------------------ #
            # Phase 1: Database deletion
            # The database's ON DELETE CASCADE foreign keys remove all related
            # Datasets, Samples, Features, Measurements, and Files.
            # ------------------------------------------------------------------ #
            try:
                await session.delete(study)
                await session.commit()
                logger.info(
                    "Phase 1 complete — study id=%d ('%s') deleted from database.",
                    study_id,
                    study_name,
                )
            except Exception as exc:
                await session.rollback()
                logger.critical(
                    "Database error during deletion — transaction rolled back: %s", exc
                )
                sys.exit(2)
    finally:
        await engine.dispose()

    # ---------------------------------------------------------------------- #
    # Phase 2: File system cleanup (only reached after successful commit)
    # Only files whose resolved path is within STORAGE_DIR are deleted.
    # ---------------------------------------------------------------------- #
    deleted_count = 0
    for path in file_paths:
        # Safety guard: refuse to delete anything outside the storage root.
        try:
            path.resolve().relative_to(storage_dir)
        except ValueError:
            logger.error(
                "Refusing to delete %s — resolved path is outside STORAGE_DIR %s",
                path,
                storage_dir,
            )
            continue

        if path.exists():
            try:
                path.unlink()
                deleted_count += 1
                logger.info("Deleted file: %s", path)
            except OSError as exc:
                logger.error("Could not delete file %s: %s", path, exc)
        else:
            logger.warning("File already missing (skipping): %s", path)

    for staging_dir in staging_dirs:
        if staging_dir.exists() and not any(staging_dir.iterdir()):
            try:
                staging_dir.rmdir()
                logger.info("Removed empty staging directory: %s", staging_dir)
            except OSError as exc:
                logger.warning(
                    "Could not remove staging directory %s: %s", staging_dir, exc
                )

    logger.info(
        "Phase 2 complete — %d physical file(s) deleted.", deleted_count
    )
    logger.info(
        "Study id=%d ('%s') fully removed from database and filesystem.",
        study_id,
        study_name,
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    if len(sys.argv) != 2:
        print(f"Usage: python {Path(__file__).name} <study_id>", file=sys.stderr)
        sys.exit(1)

    try:
        study_id = int(sys.argv[1])
    except ValueError:
        logger.error("study_id must be an integer, got: %r", sys.argv[1])
        sys.exit(1)

    asyncio.run(delete_study(study_id))


if __name__ == "__main__":
    main()
