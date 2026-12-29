"""Study search and autocomplete."""

from __future__ import annotations

import json
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import String, asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

import models
import schemas
import search_fts
from database import get_session

router = APIRouter()


def _as_json_number(value: str) -> int | float | None:
    """Return ``value`` as the JSON number it spells, or None ("9606" -> 9606)."""
    try:
        parsed = json.loads(value)
    except ValueError:
        return None
    if isinstance(parsed, bool) or not isinstance(parsed, (int, float)):
        return None
    return parsed


# Regex for valid JSONB ontology filter keys (alphanumeric + underscore, must
# start with a letter or underscore).  Validated to prevent JSON path injection
# on SQLite where paths are interpolated into strings.
_ONTOLOGY_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


# Max prefix length used when deduplicating dataset-level feature matches
# by (dataset_id, feature_name).
_FEATURE_NAME_KEY_LENGTH = 50


@router.get("/search", response_model=dict[str, Any])
async def search_studies(
    request: Request,
    q: str | None = Query(
        None,
        description=(
            "Full-text search query applied to study name, description, and dataset-level content"
        ),
    ),
    limit: int = Query(50, gt=0, le=100),
    cursor: int | None = Query(None),
    fields: str | None = Query(
        None,
        description=(
            "Comma-separated list of fields to search. "
            "Supported values: study, dataset, modality, description, samples, features. "
            "Omit or pass all values to search everywhere (default behavior)."
        ),
    ),
    session: AsyncSession = Depends(get_session),
):
    """Global search across studies and dataset-level content.

    **Full-text search** (``q``) matches against:
    - study name and description, as whole words after stemming (tsvector on
      PostgreSQL, FTS5 on SQLite)
    - study ontology term values
    - dataset name, description, and modality
    - feature names within datasets
    - sample names within datasets

    **Field scoping** (``fields``) restricts the search to a subset of fields:
    - ``study`` — study name
    - ``description`` — study and dataset descriptions
    - ``dataset`` — dataset names
    - ``modality`` — dataset modality labels
    - ``features`` — feature (gene/protein) names
    - ``samples`` — sample names

    When ``fields`` is omitted, all fields are searched (default behavior).

    **Ontology filters** — any extra query parameter that is *not* one of
    ``q``, ``limit``, ``cursor``, or ``fields`` is treated as an exact-match
    filter on a key inside the ``studies.ontology`` JSONB column::

        GET /search?q=diabetes&ncbi_taxon_id=9606&modality=time_series

    Multiple ontology filters are combined with AND semantics.

    **Order and pagination.** With a text query (``q``) and study-level fields,
    studies are ordered by relevance (PostgreSQL ``ts_rank``, SQLite FTS5 BM25;
    each study carries its ``relevance``, comparable within one backend only),
    and ``next_cursor`` is an offset into that order.  Without a text query they
    are ordered by id and ``next_cursor`` is the last id.  ``order`` in the
    response says which ("relevance" or "id"); pass ``next_cursor`` back as is.

    Returns paginated :class:`schemas.StudySummary` objects plus enriched
    result summaries: ``dataset_matches``, ``measurement_info``,
    ``matrix_info``, ``modality_distribution``, and ``tissue_distribution``.
    """
    _all_search_fields = {"study", "dataset", "modality", "description", "samples", "features"}
    reserved = {"q", "limit", "cursor", "fields"}

    # Parse enabled fields; default to all when not specified.
    # Frontend may send fields=_none to indicate "search nothing" (all checkboxes unchecked).
    if fields:
        if fields.strip() == "_none":
            enabled_fields: set = set()
        else:
            enabled_fields = {
                f.strip() for f in fields.split(",") if f.strip() in _all_search_fields
            }
            if not enabled_fields:
                enabled_fields = _all_search_fields
    else:
        enabled_fields = _all_search_fields

    ontology_filters: dict[str, str] = {
        k: v for k, v in request.query_params.items() if k not in reserved
    }

    # Validate ontology filter keys to prevent path injection.
    for key in ontology_filters:
        if not _ONTOLOGY_KEY_RE.match(key):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Invalid ontology filter key: {key!r}. Keys must match [A-Za-z_][A-Za-z0-9_]*."
                ),
            )

    is_postgres = session.get_bind().dialect.name == "postgresql"

    # ── Study-level search ────────────────────────────────────────────────────
    study_stmt = select(models.Study).where(models.Study.is_deleted.is_(False))

    search_study_level = "study" in enabled_fields or "description" in enabled_fields
    # With a text query, studies are ordered by relevance (ts_rank / BM25) and
    # the cursor is an offset into that order; without one, by id with an id cursor.
    score_expr = None
    if q and search_study_level:
        if is_postgres:
            # On PostgreSQL, honor field scoping:
            # - if both study and description are enabled, use the combined search_vector;
            # - otherwise, build field-specific to_tsvector conditions.
            tsquery = func.plainto_tsquery("english", q)
            if "study" in enabled_fields and "description" in enabled_fields:
                study_stmt = study_stmt.where(models.Study.search_vector.op("@@")(tsquery))
                score_expr = func.ts_rank(models.Study.search_vector, tsquery)
            else:
                study_conditions = []
                scores = []
                for field, column in (
                    ("study", models.Study.name),
                    ("description", models.Study.description),
                ):
                    if field in enabled_fields:
                        vector = func.to_tsvector("english", func.coalesce(column, ""))
                        study_conditions.append(vector.op("@@")(tsquery))
                        scores.append(func.ts_rank(vector, tsquery))
                if study_conditions:
                    study_stmt = study_stmt.where(or_(*study_conditions))
                    score_expr = scores[0] if len(scores) == 1 else scores[0] + scores[1]
        else:
            # SQLite: the FTS5 table studies_fts gives the same word-and-stem
            # matching as the tsvector search above (see search_fts.py).
            fts_columns = [
                column
                for field, column in (("study", "name"), ("description", "description"))
                if field in enabled_fields
            ]
            expression = search_fts.match_expression(q, fts_columns)
            if expression is None:
                study_stmt = study_stmt.where(models.Study.id.is_(None))
            else:
                fts = search_fts.ranked_matches(expression)
                study_stmt = study_stmt.join(fts, fts.c.fts_id == models.Study.id)
                score_expr = fts.c.fts_score
    elif q and not search_study_level:
        # No study-level text search enabled; return an empty paginated set from study query.
        study_stmt = study_stmt.where(models.Study.id.is_(None))

    for key, value in ontology_filters.items():
        if is_postgres:
            # A query value is always a string, but the stored value may be a
            # number (ncbi_taxon_id: 9606).  Match either, as SQLite's text
            # comparison does; containment (@>) keeps the GIN index usable.
            candidates: list[Any] = [value]
            number = _as_json_number(value)
            if number is not None:
                candidates.append(number)
            study_stmt = study_stmt.where(
                or_(
                    *(
                        models.Study.ontology.op("@>")(
                            func.cast({key: c}, models.Study.ontology.type)
                        )
                        for c in candidates
                    )
                )
            )
        else:
            study_stmt = study_stmt.where(
                func.cast(
                    func.json_extract(models.Study.ontology, f"$.{key}"),
                    String,
                )
                == value
            )

    # Pagination: by relevance with an offset cursor, or by id with an id cursor.
    next_cursor = None
    relevance: dict[int, float] = {}
    if score_expr is not None:
        offset = max(cursor or 0, 0)
        study_stmt = (
            study_stmt.add_columns(score_expr.label("relevance"))
            .order_by(desc("relevance"), asc(models.Study.id))
            .offset(offset)
            .limit(limit + 1)
        )
        rows = (await session.execute(study_stmt)).all()
        if len(rows) > limit:
            next_cursor = offset + limit
            rows = rows[:limit]
        study_items = [row[0] for row in rows]
        relevance = {row[0].id: float(row[1]) for row in rows}
    else:
        if cursor is not None:
            study_stmt = study_stmt.where(models.Study.id > cursor)
        study_stmt = study_stmt.order_by(asc(models.Study.id)).limit(limit + 1)
        study_items = (await session.execute(study_stmt)).scalars().all()
        if len(study_items) > limit:
            next_cursor = study_items[limit - 1].id
            study_items = study_items[:limit]

    study_ids_from_studies = {s.id for s in study_items}

    # ── Dataset-level pattern search (across all studies) ────────────────────
    # When a query is present, search datasets and features for pattern matches
    # so the result set covers dataset-level content across all studies.
    # Field scoping is applied: only search the fields in `enabled_fields`.
    dataset_matches: list[dict[str, Any]] = []
    extra_study_ids: set = set()

    if q:
        like_q = f"%{q.lower()}%"

        # Search datasets: name, description, modality (scoped by enabled_fields)
        ds_conditions = []
        if "dataset" in enabled_fields:
            ds_conditions.append(models.Dataset.name.ilike(like_q))
        if "description" in enabled_fields:
            ds_conditions.append(models.Dataset.description.ilike(like_q))
        if "modality" in enabled_fields:
            ds_conditions.append(models.Dataset.modality.ilike(like_q))

        if ds_conditions:
            ds_stmt = (
                select(models.Dataset)
                .join(models.Study, models.Dataset.study_id == models.Study.id)
                .where(
                    models.Dataset.is_deleted.is_(False),
                    models.Dataset.is_archived.is_(False),
                    models.Study.is_deleted.is_(False),
                    or_(*ds_conditions),
                )
                .order_by(asc(models.Dataset.id))
                .limit(200)
            )
            ds_result = await session.execute(ds_stmt)
            matched_datasets = ds_result.scalars().all()

            for ds in matched_datasets:
                matched_fields = []
                if "dataset" in enabled_fields and ds.name and q.lower() in ds.name.lower():
                    matched_fields.append({"field": "dataset_name", "snippet": ds.name})
                if (
                    "description" in enabled_fields
                    and ds.description
                    and q.lower() in ds.description.lower()
                ):
                    matched_fields.append(
                        {"field": "dataset_description", "snippet": ds.description[:200]}
                    )
                if (
                    "modality" in enabled_fields
                    and ds.modality
                    and q.lower() in ds.modality.lower()
                ):
                    matched_fields.append({"field": "modality", "snippet": ds.modality})
                if matched_fields:
                    dataset_matches.append(
                        {
                            "dataset_id": ds.id,
                            "dataset_name": ds.name,
                            "study_id": ds.study_id,
                            "modality": ds.modality,
                            "match_type": "dataset",
                            "matched_fields": matched_fields,
                        }
                    )
                    if ds.study_id is not None:
                        extra_study_ids.add(ds.study_id)

        # Search features: name across all datasets (when features field is enabled)
        if "features" in enabled_fields:
            feat_stmt = (
                select(
                    models.Feature,
                    models.Dataset.study_id,
                    models.Dataset.name.label("dataset_name"),
                    models.Dataset.modality,
                )
                .join(models.Dataset, models.Feature.dataset_id == models.Dataset.id)
                .join(models.Study, models.Dataset.study_id == models.Study.id)
                .where(
                    models.Dataset.is_deleted.is_(False),
                    models.Dataset.is_archived.is_(False),
                    models.Study.is_deleted.is_(False),
                    models.Feature.name.ilike(like_q),
                )
                .order_by(asc(models.Feature.id))
                .limit(200)
            )
            feat_result = await session.execute(feat_stmt)
            feat_rows = feat_result.all()

            # Deduplicate by dataset_id; aggregate up to FEATURE_MATCH_MAX matched
            # feature names per dataset.
            _FEATURE_MATCH_MAX = 5
            seen_feat_datasets: dict[int, dict[str, Any]] = {}
            for row in feat_rows:
                feat = row[0]
                study_id = row[1]
                ds_name = row[2]
                modality = row[3]
                existing_match = seen_feat_datasets.get(feat.dataset_id)
                if existing_match is None:
                    match_entry: dict[str, Any] = {
                        "dataset_id": feat.dataset_id,
                        "dataset_name": ds_name,
                        "study_id": study_id,
                        "modality": modality,
                        "match_type": "feature",
                        "matched_fields": [{"field": "feature_name", "snippet": feat.name}],
                    }
                    dataset_matches.append(match_entry)
                    seen_feat_datasets[feat.dataset_id] = match_entry
                    if study_id is not None:
                        extra_study_ids.add(study_id)
                else:
                    matched_fields_list = existing_match.get("matched_fields") or []
                    if len(matched_fields_list) < _FEATURE_MATCH_MAX:
                        matched_fields_list.append({"field": "feature_name", "snippet": feat.name})
                        existing_match["matched_fields"] = matched_fields_list

        # Search samples: name across all datasets (when samples field is enabled)
        if "samples" in enabled_fields:
            sample_stmt = (
                select(
                    models.Sample,
                    models.Dataset.study_id,
                    models.Dataset.name.label("dataset_name"),
                    models.Dataset.modality,
                )
                .join(models.Dataset, models.Sample.dataset_id == models.Dataset.id)
                .join(models.Study, models.Dataset.study_id == models.Study.id)
                .where(
                    models.Dataset.is_deleted.is_(False),
                    models.Dataset.is_archived.is_(False),
                    models.Study.is_deleted.is_(False),
                    models.Sample.name.ilike(like_q),
                )
                .order_by(asc(models.Sample.id))
                .limit(200)
            )
            sample_result = await session.execute(sample_stmt)
            sample_rows = sample_result.all()

            # Deduplicate by dataset to avoid flooding the matches list
            seen_sample_datasets: set = set()
            for row in sample_rows:
                sample = row[0]
                study_id = row[1]
                ds_name = row[2]
                modality = row[3]
                if sample.dataset_id not in seen_sample_datasets:
                    seen_sample_datasets.add(sample.dataset_id)
                    dataset_matches.append(
                        {
                            "dataset_id": sample.dataset_id,
                            "dataset_name": ds_name,
                            "study_id": study_id,
                            "modality": modality,
                            "match_type": "sample",
                            "matched_fields": [{"field": "sample_name", "snippet": sample.name}],
                        }
                    )
                    if study_id is not None:
                        extra_study_ids.add(study_id)

    # ── Collect all matched study IDs ────────────────────────────────────────
    all_matched_study_ids = study_ids_from_studies | extra_study_ids

    # Fetch any extra studies found via dataset/feature matches (not already in paginated list)
    extra_studies: list[models.Study] = []
    extra_ids_to_fetch = extra_study_ids - study_ids_from_studies
    if extra_ids_to_fetch:
        extra_stmt = select(models.Study).where(
            models.Study.is_deleted.is_(False),
            models.Study.id.in_(extra_ids_to_fetch),
        )
        extra_result = await session.execute(extra_stmt)
        extra_studies = list(extra_result.scalars().all())

    all_studies = list(study_items) + extra_studies

    # ── Aggregate summaries from matched studies ──────────────────────────────
    # Fetch all non-archived datasets belonging to matched studies for aggregation.
    agg_datasets: list[models.Dataset] = []
    if all_matched_study_ids:
        agg_ds_stmt = select(models.Dataset).where(
            models.Dataset.study_id.in_(all_matched_study_ids),
            models.Dataset.is_deleted.is_(False),
            models.Dataset.is_archived.is_(False),
        )
        agg_ds_result = await session.execute(agg_ds_stmt)
        agg_datasets = list(agg_ds_result.scalars().all())

    # Modality distribution — from actual datasets
    modality_counts: dict[str, int] = {}
    for ds in agg_datasets:
        if ds.modality:
            modality_counts[ds.modality] = modality_counts.get(ds.modality, 0) + 1

    modality_distribution = [
        {"modality": k, "count": v} for k, v in sorted(modality_counts.items(), key=lambda x: -x[1])
    ]

    # Tissue distribution — from study ontology
    tissue_counts: dict[str, int] = {}
    for study in all_studies:
        ont = study.ontology or {}
        tissue = ont.get("tissue")
        if tissue:
            t = str(tissue)
            tissue_counts[t] = tissue_counts.get(t, 0) + 1

    tissue_distribution = [
        {"tissue": k, "count": v} for k, v in sorted(tissue_counts.items(), key=lambda x: -x[1])
    ]

    # Measurement info — distinct measurement types across matched datasets
    measurement_info: dict[str, Any] = {
        "total_datasets": len(agg_datasets),
        "modality_counts": modality_counts,
    }
    if agg_datasets:
        ds_ids = [ds.id for ds in agg_datasets]
        mtype_stmt = (
            select(
                models.Measurement.measurement_type, func.count(models.Measurement.id).label("cnt")
            )
            .where(
                models.Measurement.feature_id.in_(
                    select(models.Feature.id).where(models.Feature.dataset_id.in_(ds_ids))
                ),
                models.Measurement.is_deleted.is_(False),
            )
            .group_by(models.Measurement.measurement_type)
            .order_by(asc(models.Measurement.measurement_type))
        )
        mtype_result = await session.execute(mtype_stmt)
        measurement_types = [
            {"measurement_type": row[0] or "unspecified", "count": row[1]}
            for row in mtype_result.all()
        ]
        measurement_info["measurement_types"] = measurement_types
    else:
        measurement_info["measurement_types"] = []

    # Matrix info — dataset-level summary
    # datasets_with_accessions: count datasets whose parent study has accession data.
    study_ids_with_accessions = {
        s.id for s in all_studies if s.accessions and len(s.accessions) > 0
    }
    datasets_with_accessions_count = sum(
        1 for ds in agg_datasets if getattr(ds, "study_id", None) in study_ids_with_accessions
    )
    matrix_info = {
        "total_datasets": len(agg_datasets),
        "datasets_with_accessions": datasets_with_accessions_count,
        "accession_sources": sorted(
            {src for s in all_studies if s.accessions for src in s.accessions.keys()}
        ),
        "modalities_present": sorted(modality_counts.keys()),
    }

    return {
        "query": q or "",
        "order": "relevance" if score_expr is not None else "id",
        "data": [
            schemas.StudySummary.model_validate(item).model_copy(
                update={"relevance": relevance.get(item.id)}
            )
            for item in study_items
        ],
        "next_cursor": next_cursor,
        "match_summary": {
            # total_studies reflects the paginated study_items set (what is returned in data).
            # Additional studies found via dataset/feature/sample matches are surfaced via
            # dataset_matches provenance and included in aggregations, but not in data.
            "total_studies": len(study_items),
            "total_dataset_matches": len(dataset_matches),
            "total_datasets": len(agg_datasets),
        },
        "dataset_matches": dataset_matches[:100],
        "measurement_info": measurement_info,
        "matrix_info": matrix_info,
        "modality_distribution": modality_distribution,
        "tissue_distribution": tissue_distribution,
    }


@router.get("/search/autocomplete", response_model=dict[str, Any])
async def search_autocomplete(
    q: str = Query(..., min_length=1, description="Partial term to auto-complete"),
    limit: int = Query(10, gt=0, le=50),
    session: AsyncSession = Depends(get_session),
):
    """Auto-complete suggestions for the Discovery Engine search bar.

    Returns up to ``limit`` matching biological feature names (genes/proteins)
    and distinct ontology term values (disease, organism common names extracted
    from the ``studies.ontology`` JSONB column) whose text starts with or
    contains the supplied partial query ``q``.

    Results are divided into two lists:

    * ``features`` – distinct feature names from the ``features`` table that
      match ``q`` case-insensitively.
    * ``ontology_terms`` – ``{key, value}`` pairs extracted from the
      ``studies.ontology`` column for the keys ``disease`` and
      ``organism_name``.  Only non-null string-valued entries that match ``q``
      are returned.
    """
    like_q = f"%{q.lower()}%"

    # ------------------------------------------------------------------
    # 1. Feature name suggestions
    # ------------------------------------------------------------------
    feat_stmt = (
        select(models.Feature.name)
        .join(models.Dataset, models.Feature.dataset_id == models.Dataset.id)
        .join(models.Study, models.Dataset.study_id == models.Study.id)
        .where(
            models.Feature.name.ilike(like_q),
            models.Study.is_deleted.is_(False),
            models.Dataset.is_deleted.is_(False),
            models.Dataset.is_archived.is_(False),
        )
        .distinct()
        .order_by(models.Feature.name)
        .limit(limit)
    )
    feat_result = await session.execute(feat_stmt)
    feature_names: list[str] = [row[0] for row in feat_result.all()]

    # ------------------------------------------------------------------
    # 2. Ontology term suggestions (disease + organism_name)
    # ------------------------------------------------------------------
    is_postgres = session.get_bind().dialect.name == "postgresql"
    ontology_terms: list[dict[str, str]] = []

    for ont_key in ("disease", "organism_name"):
        if is_postgres:
            # Extract the text value for each key from the JSONB column.
            value_expr = models.Study.ontology[ont_key].astext
        else:
            value_expr = func.json_extract(models.Study.ontology, f"$.{ont_key}")

        ont_stmt = (
            select(value_expr)
            .where(
                models.Study.is_deleted.is_(False),
                models.Study.ontology.isnot(None),
                value_expr.isnot(None),
                func.lower(func.cast(value_expr, String)).contains(q.lower()),
            )
            .distinct()
            .order_by(value_expr)
            .limit(limit)
        )
        ont_result = await session.execute(ont_stmt)
        for row in ont_result.all():
            val = row[0]
            if val is not None:
                ontology_terms.append({"key": ont_key, "value": str(val)})

    return {"features": feature_names, "ontology_terms": ontology_terms}


@router.post("/search", response_model=dict[str, Any])
async def search(
    query: dict[str, Any],
    session: AsyncSession = Depends(get_session),
):
    """Generic search endpoint. Accepts a JSON body with keys such as 'term' and 'modality'.

    For demonstration purposes this endpoint performs a simple search on feature
    names and sample names containing the provided term. In a production
    implementation you would want to implement a more robust search using
    full-text indices or a search engine.
    """
    term: str | None = query.get("term")
    modality: str | None = query.get("modality")
    if not term:
        return {"samples": [], "features": []}
    term_like = f"%{term.lower()}%"
    # Search samples
    stmt_samples = select(models.Sample).where(models.Sample.name.ilike(term_like))
    if modality:
        stmt_samples = stmt_samples.join(models.Dataset).where(models.Dataset.modality == modality)
    res_samples = await session.execute(stmt_samples.limit(20))
    samples = res_samples.scalars().all()
    # Search features
    stmt_features = select(models.Feature).where(models.Feature.name.ilike(term_like))
    if modality:
        stmt_features = stmt_features.join(models.Dataset).where(
            models.Dataset.modality == modality
        )
    res_features = await session.execute(stmt_features.limit(20))
    features = res_features.scalars().all()
    return {
        "samples": [schemas.Sample.model_validate(s) for s in samples],
        "features": [schemas.Feature.model_validate(f) for f in features],
    }
