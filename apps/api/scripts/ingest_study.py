"""
Defensive study ingestion pipeline.

Usage::

    python ingest_study.py /path/to/study_directory

The directory must contain a ``study_manifest.json`` file that conforms to
:class:`manifest_schema.StudyManifest`. The script validates the manifest,
checks that all declared physical files exist, validates the matrix CSV
structure with pandas, then inserts the study data into PostgreSQL inside a
single atomic transaction.

Exit codes:
  0 - success
  1 - validation or I/O error
  2 - database error
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import sys
import time
import traceback
from pathlib import Path

import pandas as pd
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Allow running from the scripts/ subdirectory or directly from apps/api/
_API_DIR = Path(__file__).resolve().parent.parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

import db_migrate  # noqa: E402 (needs the sys.path entry above)
import models  # noqa: E402 (needs the sys.path entry above)
import packkit  # noqa: E402 (needs the sys.path entry above)
import storage  # noqa: E402 (needs the sys.path entry above)
from config import get_settings  # noqa: E402 (needs the sys.path entry above)
from database import create_engine_for  # noqa: E402 (needs the sys.path entry above)
from manifest_schema import StudyManifest  # noqa: E402 (needs the sys.path entry above)
from validate_dataset_qc import run_qc_pipeline  # noqa: E402 (needs the sys.path entry above)

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("ingest_study")


# ---------------------------------------------------------------------------
# Helper: read database URL from environment
# ---------------------------------------------------------------------------


def _get_database_url() -> str:
    """DATABASE_URL from the environment or .env, else the API's default (SQLite)."""
    return os.environ.get("DATABASE_URL") or get_settings().database_url


# ---------------------------------------------------------------------------
# Pre-ingestion validation helpers
# ---------------------------------------------------------------------------


def validate_manifest(study_dir: Path) -> StudyManifest:
    """Parse and validate study_manifest.json against the Pydantic schema."""
    manifest_path = study_dir / "study_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"study_manifest.json not found in '{study_dir}'")

    logger.info("Validating manifest: %s", manifest_path)
    raw_text = manifest_path.read_text(encoding="utf-8")
    try:
        raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        logger.critical("Manifest JSON decoding failed: %s", exc)
        raise ValueError(f"study_manifest.json is not valid JSON: {exc}") from exc

    try:
        manifest = StudyManifest.model_validate(raw)
    except ValidationError as exc:
        logger.critical("Manifest validation failed:\n%s", exc)
        raise

    logger.info(
        "Manifest valid: study='%s', %d dataset(s)", manifest.study_name, len(manifest.datasets)
    )
    return manifest


def assert_physical_files_exist(study_dir: Path, manifest: StudyManifest) -> None:
    """Assert that every declared file resource actually exists on disk."""
    missing: list[str] = []
    for fr in manifest.file_resources:
        p = study_dir / fr.filename
        if not p.exists():
            missing.append(str(p))

    if missing:
        msg = "The following declared files are missing on disk:\n" + "\n".join(
            f"  - {m}" for m in missing
        )
        logger.error(msg)
        raise FileNotFoundError(msg)

    logger.info("All %d declared file(s) verified on disk.", len(manifest.file_resources))


def file_checksums(study_dir: Path, manifest: StudyManifest) -> dict[str, str]:
    """MD5 of every declared file; ValueError if one differs from its checksum_md5."""
    checksums: dict[str, str] = {}
    mismatches: list[str] = []
    for fr in manifest.file_resources:
        digest = hashlib.md5()
        with open(study_dir / fr.filename, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                digest.update(chunk)
        checksums[fr.filename] = digest.hexdigest()
        if fr.checksum_md5 and fr.checksum_md5.lower() != checksums[fr.filename]:
            mismatches.append(
                f"  - {fr.filename}: manifest says {fr.checksum_md5}, "
                f"file is {checksums[fr.filename]}"
            )
    if mismatches:
        raise ValueError("Checksum mismatch:\n" + "\n".join(mismatches))
    return checksums


def validate_matrix_csv(matrix_path: Path) -> pd.DataFrame:
    """
    Load and validate a matrix CSV file.

    Expected format: rows = features, columns = sample names (first column is
    the feature identifier). Enforces:
    - No duplicate feature (row) identifiers
    - No duplicate sample (column) names
    - All measurement values are valid floats (NaN is allowed and will be
      skipped during insertion)
    """
    logger.info("Validating matrix CSV: %s", matrix_path)
    df = pd.read_csv(matrix_path, index_col=0)

    # Duplicate feature check
    if df.index.duplicated().any():
        dups = df.index[df.index.duplicated()].tolist()
        raise ValueError(f"Matrix '{matrix_path.name}' contains duplicate feature rows: {dups}")

    # Duplicate sample column check
    if df.columns.duplicated().any():
        dups = df.columns[df.columns.duplicated()].tolist()
        raise ValueError(f"Matrix '{matrix_path.name}' contains duplicate sample columns: {dups}")

    # Enforce all values are numeric (coerce then check)
    numeric_df = df.apply(pd.to_numeric, errors="coerce")
    non_numeric_mask = df.notna() & numeric_df.isna()
    if non_numeric_mask.any().any():
        # Vectorized extraction of offending (row, column) coordinates
        bad_series = non_numeric_mask.stack()
        bad_cells = [f"row='{r}', col='{c}'" for r, c in bad_series[bad_series].index[:10]]
        raise ValueError(f"Matrix '{matrix_path.name}' contains non-float values: {bad_cells}")

    n_nan = int(numeric_df.isna().sum().sum())
    logger.info(
        "Matrix OK: %d features × %d samples, %d NaN values will be skipped.",
        len(df.index),
        len(df.columns),
        n_nan,
    )
    return numeric_df


# ---------------------------------------------------------------------------
# Database insertion
# ---------------------------------------------------------------------------


async def ingest_study(
    study_dir: Path,
    manifest: StudyManifest,
    session: AsyncSession,
    validated_matrices: dict[str, pd.DataFrame],
    checksums: dict[str, str] | None = None,
    store: storage.Storage | None = None,
) -> dict:
    """
    Insert a single study (and all its datasets) into the database.

    The entire operation runs inside one transaction; any failure triggers an
    explicit rollback to prevent partial state.

    ``validated_matrices`` maps dataset matrix filename → pre-validated DataFrame
    from the preflight step, so we do not re-read or re-parse the CSVs.

    The declared files are copied into the configured storage under
    ``studies/<study id>/``; if the transaction fails, the copies are removed.

    Returns a summary dict with counts of inserted rows.
    """
    summary: dict = {
        "study_name": manifest.study_name,
        "datasets": [],
        "total_features": 0,
        "total_samples": 0,
        "total_measurements": 0,
    }
    store = store or storage.get_storage()
    checksums = checksums if checksums is not None else file_checksums(study_dir, manifest)
    stored_keys: list[str] = []

    try:
        # ------------------------------------------------------------------
        # Insert Study
        # ------------------------------------------------------------------
        logger.info("Inserting study: '%s'", manifest.study_name)
        study_row = models.Study(
            name=manifest.study_name,
            description=manifest.description,
            publication=(
                manifest.publication.model_dump(exclude_none=True) if manifest.publication else None
            ),
            ontology=manifest.ontology.model_dump(exclude_none=True),
            accessions=(
                manifest.accessions.model_dump(exclude_none=True) if manifest.accessions else None
            ),
        )
        session.add(study_row)
        await session.flush()
        logger.info("Study inserted with id=%s", study_row.id)

        # ------------------------------------------------------------------
        # Register file resources
        # ------------------------------------------------------------------
        file_id_by_name: dict[str, int] = {}
        for fr in manifest.file_resources:
            file_path = study_dir / fr.filename
            key = f"studies/{study_row.id}/{fr.filename}"
            with open(file_path, "rb") as fh:
                store.put(key, fh)
            stored_keys.append(key)
            file_row = models.File(
                dataset_id=None,
                path=key,
                file_type=fr.file_type,
                size_bytes=file_path.stat().st_size,
                checksum=checksums[fr.filename],
                description=fr.description,
            )
            session.add(file_row)
            await session.flush()
            file_id_by_name[fr.filename] = file_row.id
        logger.info("Registered %d file resource(s).", len(file_id_by_name))

        # ------------------------------------------------------------------
        # Process each dataset
        # ------------------------------------------------------------------
        for ds_manifest in manifest.datasets:
            matrix_df = validated_matrices[ds_manifest.matrix_file]
            ds_summary = await _ingest_dataset(
                study_id=study_row.id,
                ds_manifest=ds_manifest,
                matrix_df=matrix_df,
                session=session,
                file_id_by_name=file_id_by_name,
            )
            summary["datasets"].append(ds_summary)
            summary["total_features"] += ds_summary["n_features"]
            summary["total_samples"] += ds_summary["n_samples"]
            summary["total_measurements"] += ds_summary["n_measurements"]

        await session.commit()
        logger.info("Transaction committed successfully.")

    except Exception:
        logger.error(
            "Error during ingestion – rolling back transaction:\n%s", traceback.format_exc()
        )
        await session.rollback()
        for key in stored_keys:
            try:
                store.delete(key)
            except Exception:  # noqa: BLE001 - best effort; audit_storage reports leftovers
                logger.warning("Could not remove %s from storage after the rollback.", key)
        raise

    return summary


async def _ingest_dataset(
    study_id: int,
    ds_manifest,
    matrix_df: pd.DataFrame,
    session: AsyncSession,
    file_id_by_name: dict[str, int],
) -> dict:
    """Insert a single dataset and return per-dataset counts."""
    logger.info("Processing dataset '%s' (modality=%s)", ds_manifest.name, ds_manifest.modality)

    # Insert Dataset row
    dataset_row = models.Dataset(
        study_id=study_id,
        name=ds_manifest.name,
        description=ds_manifest.description,
        modality=ds_manifest.modality,
        time_unit=ds_manifest.time_unit,
    )
    session.add(dataset_row)
    await session.flush()
    logger.info("Dataset inserted with id=%s", dataset_row.id)

    # Link matrix file to this dataset via ORM update
    matrix_file_id = file_id_by_name.get(ds_manifest.matrix_file)
    if matrix_file_id is None:
        raise RuntimeError(
            f"Matrix file '{ds_manifest.matrix_file}' for dataset '{ds_manifest.name}' "
            "was not assigned a file id. This indicates an internal inconsistency "
            "between manifest validation and file ingestion."
        )
    matrix_file = await session.get(models.File, matrix_file_id)
    if matrix_file is None:
        raise RuntimeError(
            f"Matrix file id {matrix_file_id!r} for dataset '{ds_manifest.name}' "
            "does not exist in the database."
        )
    matrix_file.dataset_id = dataset_row.id

    # Link optional sample metadata file to this dataset
    if ds_manifest.sample_metadata_file:
        meta_file_id = file_id_by_name.get(ds_manifest.sample_metadata_file)
        if meta_file_id is not None:
            meta_file = await session.get(models.File, meta_file_id)
            if meta_file is not None:
                meta_file.dataset_id = dataset_row.id

    sample_names: list[str] = list(matrix_df.columns)
    feature_names: list[str] = list(matrix_df.index)

    # ------------------------------------------------------------------
    # Insert Samples (bulk)
    # ------------------------------------------------------------------
    sample_rows = [
        models.Sample(
            dataset_id=dataset_row.id,
            name=name,
        )
        for name in sample_names
    ]
    session.add_all(sample_rows)
    await session.flush()

    sample_id_map: dict[str, int] = {s.name: s.id for s in sample_rows}
    logger.info("Inserted %d sample(s) for dataset '%s'.", len(sample_rows), ds_manifest.name)

    # ------------------------------------------------------------------
    # Insert Features (bulk)
    # ------------------------------------------------------------------
    feature_type = _infer_feature_type(ds_manifest.modality)
    feature_rows = [
        models.Feature(
            dataset_id=dataset_row.id,
            name=name,
            feature_type=feature_type,
        )
        for name in feature_names
    ]
    session.add_all(feature_rows)
    await session.flush()

    feature_id_map: dict[str, int] = {f.name: f.id for f in feature_rows}
    logger.info("Inserted %d feature(s) for dataset '%s'.", len(feature_rows), ds_manifest.name)

    # ------------------------------------------------------------------
    # Insert Measurements (streaming bulk, skip NaN)
    # ------------------------------------------------------------------
    # Extract all non-NaN cells via vectorized pandas stack, then insert in
    # bounded chunks so peak memory stays proportional to _CHUNK, not to the
    # full matrix size.
    _CHUNK = 5000
    stacked = matrix_df.stack(future_stack=True).dropna()
    n_measurements = 0
    chunk: list[models.Measurement] = []

    for (feat_name, sample_name), val in stacked.items():
        feat_id = feature_id_map.get(feat_name)
        s_id = sample_id_map.get(sample_name)
        if feat_id is None or s_id is None:
            # This should never happen since features/samples were built from
            # the same DataFrame; raising here prevents silent data loss.
            raise RuntimeError(
                f"Invariant violation: no database id for "
                f"feature='{feat_name}', sample='{sample_name}' in dataset "
                f"'{ds_manifest.name}'. This indicates a mismatch between the "
                "measurement matrix and the registered features/samples."
            )
        chunk.append(
            models.Measurement(
                sample_id=s_id,
                feature_id=feat_id,
                value=float(val),
            )
        )
        if len(chunk) >= _CHUNK:
            session.add_all(chunk)
            await session.flush()
            n_measurements += len(chunk)
            chunk = []

    if chunk:
        session.add_all(chunk)
        await session.flush()
        n_measurements += len(chunk)

    logger.info(
        "Inserted %d measurement(s) for dataset '%s'.",
        n_measurements,
        ds_manifest.name,
    )

    return {
        "name": ds_manifest.name,
        "modality": ds_manifest.modality,
        "n_samples": len(sample_rows),
        "n_features": len(feature_rows),
        "n_measurements": n_measurements,
        "dataset_id": dataset_row.id,
        "matrix_file": ds_manifest.matrix_file,
    }


def _infer_feature_type(modality: str) -> str:
    """The feature type the enabled pack for ``modality`` declares, else "custom"."""
    return packkit.default_feature_type(modality) or "custom"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def main(study_dir_str: str) -> None:
    study_dir = Path(study_dir_str).resolve()
    if not study_dir.is_dir():
        logger.critical("Study directory does not exist: %s", study_dir)
        sys.exit(1)

    start_time = time.monotonic()
    logger.info("=== Study Ingestion Pipeline starting ===")
    logger.info("Study directory: %s", study_dir)

    # Step 1: Validate manifest
    try:
        manifest = validate_manifest(study_dir)
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        logger.critical("Pre-ingestion manifest validation failed: %s", exc)
        sys.exit(1)

    # Step 2: Assert physical files exist
    try:
        assert_physical_files_exist(study_dir, manifest)
    except FileNotFoundError as exc:
        logger.critical("Physical file assertion failed: %s", exc)
        sys.exit(1)

    # Step 2b: Checksums (fail before any write when a declared checksum differs).
    try:
        checksums = file_checksums(study_dir, manifest)
    except ValueError as exc:
        logger.critical("%s", exc)
        sys.exit(1)

    # Step 3: Validate all matrix CSVs up-front (fail fast before any DB write).
    # Store the validated DataFrames so ingest_study can reuse them without
    # re-reading or re-parsing the same files.
    validated_matrices: dict[str, pd.DataFrame] = {}
    for ds in manifest.datasets:
        matrix_path = study_dir / ds.matrix_file
        try:
            validated_matrices[ds.matrix_file] = validate_matrix_csv(matrix_path)
        except (ValueError, Exception) as exc:
            logger.critical("Matrix validation failed for '%s': %s", ds.matrix_file, exc)
            sys.exit(1)

    # Step 4: Connect to database and run transaction
    try:
        db_url = _get_database_url()
    except RuntimeError as exc:
        logger.critical("%s", exc)
        sys.exit(2)

    # Bring the schema up to date first, as the API does at start-up.
    if get_settings().auto_migrate:
        db_migrate.upgrade_head(db_url)

    engine = create_engine_for(db_url, echo=False)
    maker = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)

    try:
        async with maker() as session:
            summary = await ingest_study(
                study_dir, manifest, session, validated_matrices, checksums=checksums
            )
    except Exception as exc:
        logger.critical("Ingestion aborted due to database error: %s", exc)
        await engine.dispose()
        sys.exit(2)
    finally:
        await engine.dispose()

    # Step 5: Background QA validation pipeline – runs immediately after the
    # ingestion transaction commits successfully.  A failure here does NOT
    # abort the pipeline; the ingested data is preserved and the error is
    # logged so operators can re-run QA manually if needed.
    logger.info("=== Running background QA validation pipeline ===")
    engine_qc = create_engine_for(db_url, echo=False)
    maker_qc = async_sessionmaker(bind=engine_qc, expire_on_commit=False, class_=AsyncSession)
    qc_all_ok = True
    try:
        for ds_summary in summary["datasets"]:
            dataset_id = ds_summary.get("dataset_id")
            matrix_file = ds_summary.get("matrix_file")
            ds_name = ds_summary.get("name", "<unknown>")
            if dataset_id is None or matrix_file is None:
                logger.warning(
                    "Skipping QA for dataset '%s': summary is missing "
                    "dataset_id or matrix_file (got %r).",
                    ds_name,
                    ds_summary,
                )
                qc_all_ok = False
                continue
            matrix_df = validated_matrices.get(matrix_file)
            if matrix_df is None:
                logger.warning(
                    "Skipping QA for dataset '%s': matrix file %r not found in validated matrices.",
                    ds_name,
                    matrix_file,
                )
                qc_all_ok = False
                continue
            try:
                async with maker_qc() as qc_session:
                    await run_qc_pipeline(qc_session, dataset_id, matrix_df)
            except Exception as exc:
                logger.warning(
                    "QA validation failed for dataset '%s' (id=%s, study data is preserved): %s",
                    ds_name,
                    dataset_id,
                    exc,
                    exc_info=True,
                )
                qc_all_ok = False
    finally:
        await engine_qc.dispose()

    if qc_all_ok:
        logger.info("QA validation pipeline completed for all datasets.")
    else:
        logger.warning(
            "QA validation pipeline completed with one or more errors; see warnings above."
        )

    elapsed = time.monotonic() - start_time

    # Final summary report
    logger.info("=== Ingestion Summary ===")
    logger.info("Study        : %s", summary["study_name"])
    logger.info("Elapsed time : %.2f seconds", elapsed)
    logger.info("Datasets     : %d", len(summary["datasets"]))
    logger.info("Total samples: %d", summary["total_samples"])
    logger.info("Total features: %d", summary["total_features"])
    logger.info("Total measurements: %d", summary["total_measurements"])
    for ds in summary["datasets"]:
        logger.info(
            "  [%s] modality=%s  samples=%d  features=%d  measurements=%d",
            ds["name"],
            ds["modality"],
            ds["n_samples"],
            ds["n_features"],
            ds["n_measurements"],
        )
    logger.info("=== Ingestion complete ===")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Usage: python {Path(__file__).name} <study_directory>", file=sys.stderr)
        sys.exit(1)

    asyncio.run(main(sys.argv[1]))
