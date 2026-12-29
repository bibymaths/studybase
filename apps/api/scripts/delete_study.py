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

from sqlalchemy import delete as sa_delete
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
logger = logging.getLogger("delete_study")


# ---------------------------------------------------------------------------
# Helper: read database URL from environment
# ---------------------------------------------------------------------------


def _get_database_url() -> str:
    """DATABASE_URL from the environment or .env, else the API's default (SQLite)."""
    return os.environ.get("DATABASE_URL") or get_settings().database_url


# ---------------------------------------------------------------------------
# Core deletion logic
# ---------------------------------------------------------------------------


async def delete_study(study_id: int) -> None:
    db_url = _get_database_url()
    engine = create_engine_for(db_url, echo=False)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)

    file_paths: list[str] = []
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
            confirmation = input(f"To confirm, type the exact study_id ({study_id}): ").strip()

            if confirmation != str(study_id):
                logger.info("Confirmation mismatch — aborting. No data was modified.")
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
            file_paths.extend(raw for (raw,) in path_result.all())
            # Files ingest registered without a dataset live under the study's
            # storage prefix; their rows do not cascade, so remove them here.
            prefix = f"studies/{study_id}/"
            loose = await session.execute(
                select(models.File).where(
                    models.File.dataset_id.is_(None), models.File.path.startswith(prefix)
                )
            )
            for file_row in loose.scalars().all():
                file_paths.append(file_row.path)
                await session.delete(file_row)

            # ------------------------------------------------------------------ #
            # Phase 1: Database deletion
            # The database's ON DELETE CASCADE foreign keys remove all related
            # Datasets, Samples, Features, Measurements, and Files.
            # ------------------------------------------------------------------ #
            try:
                # A SQL DELETE, so the database's ON DELETE CASCADE removes the
                # datasets, samples, features, measurements and files.  (The ORM's
                # session.delete() would set datasets.study_id to NULL instead.)
                await session.execute(sa_delete(models.Study).where(models.Study.id == study_id))
                await session.commit()
                logger.info(
                    "Phase 1 complete — study id=%d ('%s') deleted from database.",
                    study_id,
                    study_name,
                )
            except Exception as exc:
                await session.rollback()
                logger.critical("Database error during deletion — transaction rolled back: %s", exc)
                sys.exit(2)
    finally:
        await engine.dispose()

    # ---------------------------------------------------------------------- #
    # Phase 2: storage cleanup (only reached after a successful commit).
    # Everything under the study's prefix, plus its records' keys.  Absolute
    # paths from before #47 are deleted only when they are inside STORAGE_DIR.
    # ---------------------------------------------------------------------- #
    store = storage.get_storage()
    keys = set(store.keys(f"studies/{study_id}/"))
    for raw in file_paths:
        path = Path(raw)
        if not path.is_absolute():
            keys.add(raw)
        elif isinstance(store, storage.LocalStorage):
            try:
                keys.add(path.resolve().relative_to(store.root).as_posix())
            except ValueError:
                logger.error("Refusing to delete %s: it is outside STORAGE_DIR %s", raw, store.root)
        else:
            logger.error("Refusing to delete %s: not in the configured storage", raw)
    deleted_count = 0
    for key in sorted(keys):
        if not store.exists(key):
            logger.warning("Already missing from storage (skipping): %s", key)
            continue
        try:
            store.delete(key)
            deleted_count += 1
            logger.info("Deleted from storage: %s", key)
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not delete %s: %s", key, exc)

    logger.info("Phase 2 complete — %d stored file(s) deleted.", deleted_count)
    logger.info(
        "Study id=%d ('%s') fully removed from database and storage.",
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
