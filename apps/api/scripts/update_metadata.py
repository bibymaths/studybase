"""
Schema-safe study metadata editor.

Usage::

    python update_metadata.py <study_id> --manifest /path/to/study_manifest.json

The script:

  1. Loads the supplied manifest JSON and passes it through the Pydantic v2
     ``StudyManifest`` model (``StudyManifest.model_validate_json()``).  If
     validation fails the exact error messages are logged and the script exits
     without modifying the database.

  2. Inside an async SQLAlchemy transaction, updates only the top-level study
     metadata fields — ``name`` (title), ``description``, ``publication``
     (JSONB), ``accessions`` (JSONB), and ``ontology`` (JSONB).

  Matrices and measurements are explicitly **not** touched.

Exit codes:
  0 - success
  1 - validation / I/O error
  2 - database error (transaction rolled back)
"""
from __future__ import annotations


import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Allow running from the scripts/ subdirectory or directly from apps/api/
_API_DIR = Path(__file__).resolve().parent.parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

import models  # noqa: E402 (needs the sys.path entry above)
from manifest_schema import StudyManifest  # noqa: E402 (needs the sys.path entry above)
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
logger = logging.getLogger("update_metadata")


# ---------------------------------------------------------------------------
# Helper: read database URL from environment
# ---------------------------------------------------------------------------


def _get_database_url() -> str:
    """DATABASE_URL from the environment or .env, else the API's default (SQLite)."""
    return os.environ.get("DATABASE_URL") or get_settings().database_url


# ---------------------------------------------------------------------------
# Core update logic
# ---------------------------------------------------------------------------


async def update_metadata(study_id: int, manifest_path: Path) -> None:
    # ------------------------------------------------------------------ #
    # Step 1: Load and validate the manifest
    # ------------------------------------------------------------------ #
    if not manifest_path.exists():
        logger.error("Manifest file not found: %s", manifest_path)
        sys.exit(1)

    raw_json = manifest_path.read_text(encoding="utf-8")

    try:
        manifest = StudyManifest.model_validate_json(raw_json)
    except ValidationError as exc:
        logger.error(
            "Manifest validation failed — aborting without database changes:\n%s",
            exc,
        )
        sys.exit(1)

    logger.info(
        "Manifest validated successfully: study_name=%r, %d dataset(s).",
        manifest.study_name,
        len(manifest.datasets),
    )

    # ------------------------------------------------------------------ #
    # Step 2: Database update (top-level metadata only)
    # ------------------------------------------------------------------ #
    db_url = _get_database_url()
    engine = create_engine_for(db_url, echo=False)
    session_factory = async_sessionmaker(
        bind=engine, expire_on_commit=False, class_=AsyncSession
    )

    try:
        async with session_factory() as session:
            stmt = select(models.Study).where(models.Study.id == study_id)
            result = await session.execute(stmt)
            study = result.scalar_one_or_none()

            if study is None:
                logger.error("Study with id=%d not found in the database.", study_id)
                sys.exit(1)

            try:
                # Update only the top-level metadata fields; matrices/measurements
                # are intentionally left untouched.
                study.name = manifest.study_name
                study.description = manifest.description

                # Assign JSONB fields unconditionally so that a field can be
                # cleared by omitting it from the manifest (sets the column to NULL).
                study.publication = (
                    manifest.publication.model_dump(exclude_none=True)
                    if manifest.publication is not None
                    else None
                )
                study.accessions = (
                    manifest.accessions.model_dump(exclude_none=True)
                    if manifest.accessions is not None
                    else None
                )
                study.ontology = (
                    manifest.ontology.model_dump(exclude_none=True)
                    if manifest.ontology is not None
                    else None
                )

                await session.commit()
                logger.info(
                    "Metadata update committed for study id=%d ('%s').",
                    study_id,
                    manifest.study_name,
                )
            except Exception as exc:
                await session.rollback()
                logger.critical(
                    "Database error during metadata update — transaction rolled back: %s",
                    exc,
                )
                sys.exit(2)
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Update top-level study metadata from a validated manifest file."
    )
    parser.add_argument("study_id", type=int, help="Database ID of the study to update.")
    parser.add_argument(
        "--manifest",
        required=True,
        type=Path,
        help="Path to the modified study_manifest.json file.",
    )
    args = parser.parse_args()

    asyncio.run(update_metadata(args.study_id, args.manifest))


if __name__ == "__main__":
    main()
