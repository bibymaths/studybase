"""Curator dashboard and ontology edits."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import audit
import models
import schemas
from database import get_session
from deps import Principal, require_curator

router = APIRouter()


# What a "complete" study's ontology describes, and the keys that may hold
# each: the manifest's (disease_mondo, tissue_bto, cell_type_cl) and the plain
# names curators may have used (disease, tissue, cell_type).  The score is the
# fraction of these concepts with at least one non-null key.
_ONTOLOGY_CONCEPTS: dict[str, tuple[str, ...]] = {
    "taxon": ("ncbi_taxon_id",),
    "disease": ("disease_mondo", "disease"),
    "tissue": ("tissue_bto", "tissue"),
    "cell_type": ("cell_type_cl", "cell_type"),
}
#: Every key that counts (kept for importers of the old name).
_ONTOLOGY_EXPECTED_KEYS: frozenset = frozenset(k for ks in _ONTOLOGY_CONCEPTS.values() for k in ks)


def _ontology_completeness(ontology: dict | None) -> float:
    """Return a completeness score in [0.0, 1.0] for the given ontology dict."""
    if not ontology:
        return 0.0
    present = sum(
        1 for keys in _ONTOLOGY_CONCEPTS.values() if any(ontology.get(k) is not None for k in keys)
    )
    return round(present / len(_ONTOLOGY_CONCEPTS), 2)


@router.get("/admin/curation", response_model=dict[str, Any])
async def get_curation_dashboard(
    _: Principal = Depends(require_curator),
    session: AsyncSession = Depends(get_session),
):
    """Return all ingested studies with per-dataset QA/QC status and ontology
    completeness scores for the curator dashboard.

    Each row includes the study's active (non-archived, non-deleted) datasets
    and a computed ``ontology_completeness`` score that reflects how many of the
    expected ontology keys (``ncbi_taxon_id``, ``disease``, ``tissue``,
    ``cell_type``) are present and non-null.
    """
    stmt = (
        select(models.Study)
        .where(models.Study.is_deleted.is_(False))
        .order_by(asc(models.Study.id))
        .options(selectinload(models.Study.datasets))
    )
    result = await session.execute(stmt)
    studies = result.scalars().all()

    rows = []
    for study in studies:
        active_datasets = [d for d in study.datasets if not d.is_deleted and not d.is_archived]
        rows.append(
            schemas.StudyCurationRow(
                id=study.id,
                name=study.name,
                description=study.description,
                ontology=study.ontology,
                accessions=study.accessions,
                created_at=study.created_at,
                datasets=[schemas.DatasetCurationInfo.model_validate(d) for d in active_datasets],
                ontology_completeness=_ontology_completeness(study.ontology),
            ).model_dump()
        )

    return {"data": rows}


@router.patch("/admin/studies/{study_id}/ontology", response_model=dict[str, Any])
async def update_study_ontology(
    study_id: int,
    body: schemas.OntologyUpdateRequest,
    user: Principal = Depends(require_curator),
    session: AsyncSession = Depends(get_session),
):
    """Replace the ontology JSONB for a study and return the updated record.

    This endpoint is used by the curator dashboard to correct ontology tags
    (e.g., updating a MONDO disease code or adding a missing tissue term).
    The entire ``ontology`` object is replaced; partial updates are not
    supported to keep the semantics simple and auditable.
    """
    stmt = select(models.Study).where(
        models.Study.id == study_id,
        models.Study.is_deleted.is_(False),
    )
    result = await session.execute(stmt)
    study = result.scalar_one_or_none()
    if study is None:
        raise HTTPException(status_code=404, detail="Study not found")

    old_state = audit.snapshot(study)
    study.ontology = body.ontology
    study.updated_at = datetime.now(UTC).replace(tzinfo=None)
    await audit.record(
        session,
        table_name="studies",
        record_id=study.id,
        operation="UPDATE",
        user_id=user.username,
        old_data=old_state,
        new_data=audit.snapshot(study),
    )
    await session.commit()
    await session.refresh(study)

    return schemas.OntologyUpdateResponse(
        id=study.id,
        ontology=study.ontology,
        ontology_completeness=_ontology_completeness(study.ontology),
    ).model_dump()
