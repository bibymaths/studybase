"""Helper for packs' example data: one study, one dataset, its features and samples.

The manifest the study is built from is validated first (with the enabled
packs' rules), so example data follows the same rules as ingested data.
Missing values (None) are not stored: a missing measurement stays missing.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import manifest_schema
import models


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def seed_study(
    session: Any,
    *,
    name: str,
    description: str,
    modality: str,
    feature_type: str,
    features: list[tuple[str, dict]],
    samples: list[tuple[str, dict]],
    value: Callable[[int, int], float | None],
    measurement_type: str,
    ontology: dict,
    accessions: dict | None = None,
    unit: str | None = None,
) -> tuple[models.Dataset, list[models.Feature], list[models.Sample]]:
    """Insert a study with one dataset; ``value(feature_index, sample_index)``."""
    manifest = manifest_schema.StudyManifest.model_validate(
        {
            "study_name": name,
            "description": description,
            "file_resources": [{"filename": "matrix.csv", "file_type": "text/csv"}],
            "datasets": [{"name": name, "modality": modality, "matrix_file": "matrix.csv"}],
            "ontology": ontology,
            "accessions": accessions,
        }
    )
    study = models.Study(
        name=name,
        description=description,
        ontology=manifest.ontology.model_dump(exclude_none=True),
        accessions=manifest.accessions.model_dump(exclude_none=True)
        if manifest.accessions
        else None,
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(study)
    await session.flush()
    dataset = models.Dataset(
        study_id=study.id,
        name=name,
        description=description,
        modality=modality,
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(dataset)
    await session.flush()
    feature_rows = [
        models.Feature(dataset_id=dataset.id, name=n, feature_type=feature_type, meta=meta)
        for n, meta in features
    ]
    sample_rows = [
        models.Sample(
            dataset_id=dataset.id, name=n, meta=meta, created_at=_now(), updated_at=_now()
        )
        for n, meta in samples
    ]
    session.add_all(feature_rows + sample_rows)
    await session.flush()
    for i, feature in enumerate(feature_rows):
        for j, sample in enumerate(sample_rows):
            v = value(i, j)
            if v is None:
                continue
            session.add(
                models.Measurement(
                    sample_id=sample.id,
                    feature_id=feature.id,
                    value=v,
                    unit=unit,
                    measurement_type=measurement_type,
                    created_at=_now(),
                )
            )
    await session.flush()
    return dataset, feature_rows, sample_rows
