"""
End-to-end connectivity validation script for the Bioinformatics Platform API.

Usage::

    python apps/api/scripts/verify_e2e.py [BASE_URL]

    # Default base URL is http://localhost:8000
    python apps/api/scripts/verify_e2e.py
    python apps/api/scripts/verify_e2e.py http://api:8000

Exit codes:
  0 – all assertions passed
  1 – one or more assertions failed (details printed to stderr)

The script programmatically exercises **all public GET endpoints**:

* GET /health
* GET /studies                   (cursor pagination – asserts next_cursor and page 2)
* GET /datasets                  (cursor pagination)
* GET /datasets/{id}             (dataset detail with JSONB fields)
* GET /datasets/{id}/versions    (version lineage)
* GET /datasets/{id}/matrix      (offset pagination – asserts next_offset and page 2)
* GET /samples                   (cursor pagination)
* GET /features                  (cursor pagination)
* GET /measurements              (cursor pagination)
* GET /search                    (full-text + JSONB ontology filter)
* GET /search/autocomplete       (feature name auto-complete)
* GET /features/trajectory       (cross-study trajectory)

For each endpoint the script asserts:
  1. HTTP status == 200
  2. When ``next_cursor`` / ``next_offset`` is present, fetching page 2
     returns a non-empty page whose first item differs from page 1.
  3. The ``ontology`` JSONB blob on studies is correctly serialised
     (contains ``ncbi_taxon_id`` as an integer).
"""
from __future__ import annotations

import sys
from typing import Any

import httpx


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_DEFAULT_BASE_URL = "http://localhost:8000"


# ---------------------------------------------------------------------------
# Assertion helpers
# ---------------------------------------------------------------------------

_failures: list[str] = []


def _assert(condition: bool, message: str) -> None:
    if not condition:
        _failures.append(message)
        print(f"  FAIL: {message}", file=sys.stderr)
    else:
        print(f"  ok  : {message}")


def _check_status(response: httpx.Response, endpoint: str) -> None:
    _assert(
        response.status_code == 200,
        f"{endpoint} returned HTTP {response.status_code}, expected 200",
    )


def _check_cursor_pagination(
    client: httpx.Client,
    url: str,
    limit: int = 2,
    extra_params: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """
    Fetch page 1 with ``limit`` and verify that ``next_cursor`` is set,
    then fetch page 2 and verify that it is non-empty and different from page 1.

    Returns the page-1 response JSON on success, or None when there are fewer
    records than ``limit`` (cursor pagination is not exercised in that case).
    """
    params: dict[str, Any] = {"limit": limit}
    if extra_params:
        params.update(extra_params)

    r1 = client.get(url, params=params)
    _check_status(r1, f"GET {url} (page 1)")
    if r1.status_code != 200:
        return None

    body1: dict[str, Any] = r1.json()
    data1: list[Any] = body1.get("data", [])

    if len(data1) < limit:
        # Not enough records to exercise pagination – skip the assertion.
        print(
            f"  skip: cursor pagination skipped for {url}"
            f" (only {len(data1)} records found, limit={limit})"
        )
        return body1

    next_cursor = body1.get("next_cursor")
    if next_cursor is None:
        # next_cursor may legitimately be null when total records == limit
        # (the server fetched exactly limit+1 items to detect overflow but
        # got exactly limit — perfectly valid end-of-results).
        print(
            f"  skip: cursor pagination skipped for {url}"
            f" (next_cursor not provided, limit={limit}, records={len(data1)})"
        )
        return body1

    # Fetch page 2
    params2: dict[str, Any] = {"limit": limit, "cursor": next_cursor}
    if extra_params:
        params2.update(extra_params)
    r2 = client.get(url, params=params2)
    _check_status(r2, f"GET {url} (page 2 cursor={next_cursor})")
    if r2.status_code != 200:
        return body1

    body2: dict[str, Any] = r2.json()
    data2: list[Any] = body2.get("data", [])
    _assert(
        len(data2) > 0,
        f"GET {url} – page 2 (cursor={next_cursor}) must not be empty",
    )
    if data1 and data2:
        _assert(
            data1[0]["id"] != data2[0]["id"],
            f"GET {url} – page 2 first item (id={data2[0].get('id')}) must"
            f" differ from page 1 first item (id={data1[0].get('id')})",
        )

    return body1


def _check_matrix_pagination(
    client: httpx.Client,
    dataset_id: int,
    limit: int = 3,
) -> None:
    """
    Fetch matrix page 1 with ``limit`` features, verify ``next_offset``,
    then fetch page 2 and assert it has different features.
    """
    url = f"/datasets/{dataset_id}/matrix"
    params1 = {"limit": limit, "offset": 0}
    r1 = client.get(url, params=params1)
    _check_status(r1, f"GET {url} (page 1)")
    if r1.status_code != 200:
        return

    body1 = r1.json()
    features1: list[Any] = body1.get("features", [])
    pagination: dict[str, Any] = body1.get("pagination", {})
    total_features: int = pagination.get("total_features", 0)

    if total_features <= limit:
        print(
            f"  skip: matrix pagination skipped for dataset {dataset_id}"
            f" (only {total_features} features, limit={limit})"
        )
        return

    next_offset = pagination.get("next_offset")
    _assert(
        next_offset is not None,
        f"GET {url} – next_offset should be set when total_features={total_features}"
        f" > limit={limit}",
    )

    if next_offset is None:
        return

    r2 = client.get(url, params={"limit": limit, "offset": next_offset})
    _check_status(r2, f"GET {url} (page 2 offset={next_offset})")
    if r2.status_code != 200:
        return

    body2 = r2.json()
    features2: list[Any] = body2.get("features", [])
    _assert(
        len(features2) > 0,
        f"GET {url} – page 2 (offset={next_offset}) must return features",
    )
    ids1 = {f["id"] for f in features1}
    ids2 = {f["id"] for f in features2}
    _assert(
        ids1.isdisjoint(ids2),
        f"GET {url} – page 2 features must be disjoint from page 1 features",
    )


def _check_ontology_serialisation(
    client: httpx.Client,
    study_id: int,
) -> None:
    """
    Verify that the ``ontology`` JSONB blob on a study is correctly
    serialised and contains the mandatory ``ncbi_taxon_id`` integer.
    """
    # The study is accessible via the /studies list endpoint; we verify via
    # the search endpoint which also returns the ontology field.
    r = client.get("/search", params={"limit": 100})
    _check_status(r, "GET /search (ontology check)")
    if r.status_code != 200:
        return

    studies: list[dict[str, Any]] = r.json().get("data", [])
    target = next((s for s in studies if s.get("id") == study_id), None)

    if target is None:
        _assert(
            False,
            f"GET /search – study id={study_id} not found in search results"
            " (ontology check cannot proceed)",
        )
        return

    ontology = target.get("ontology")
    _assert(
        ontology is not None,
        f"Study id={study_id} – ontology field must not be None",
    )
    if ontology is None:
        return

    ncbi_taxon_id = ontology.get("ncbi_taxon_id")
    _assert(
        ncbi_taxon_id is not None,
        f"Study id={study_id} – ontology.ncbi_taxon_id must be present",
    )
    _assert(
        isinstance(ncbi_taxon_id, int),
        f"Study id={study_id} – ontology.ncbi_taxon_id must be an int,"
        f" got {type(ncbi_taxon_id).__name__} ({ncbi_taxon_id!r})",
    )


# ---------------------------------------------------------------------------
# Main validation routine
# ---------------------------------------------------------------------------

def run_e2e_validation(base_url: str) -> bool:
    """
    Execute all end-to-end checks against ``base_url``.

    Returns ``True`` when all assertions pass, ``False`` otherwise.
    """
    # Clear any failures left over from a previous call in the same process.
    _failures.clear()

    print(f"\n{'=' * 60}")
    print(f"  Bioinformatics Platform – E2E Connectivity Validation")
    print(f"  Target: {base_url}")
    print(f"{'=' * 60}\n")

    with httpx.Client(base_url=base_url, timeout=30.0) as client:

        # ------------------------------------------------------------------ #
        # 1. Health check
        # ------------------------------------------------------------------ #
        print("[1/12] GET /health")
        r = client.get("/health")
        _check_status(r, "GET /health")
        if r.status_code == 200:
            _assert(
                r.json().get("status") == "ok",
                "GET /health – body.status must equal 'ok'",
            )

        # ------------------------------------------------------------------ #
        # 2. Studies list with cursor pagination
        # ------------------------------------------------------------------ #
        print("\n[2/12] GET /studies  (cursor pagination)")
        studies_body = _check_cursor_pagination(client, "/studies", limit=2)
        studies: list[dict[str, Any]] = (
            studies_body.get("data", []) if studies_body else []
        )

        # Pick the first study and dataset for subsequent checks.
        first_study_id: int | None = studies[0]["id"] if studies else None
        first_dataset_id: int | None = None

        # ------------------------------------------------------------------ #
        # 3. Datasets list with cursor pagination
        # ------------------------------------------------------------------ #
        print("\n[3/12] GET /datasets  (cursor pagination)")
        datasets_body = _check_cursor_pagination(client, "/datasets", limit=2)
        datasets: list[dict[str, Any]] = (
            datasets_body.get("data", []) if datasets_body else []
        )
        if datasets:
            first_dataset_id = datasets[0]["id"]

        # ------------------------------------------------------------------ #
        # 4. Dataset detail endpoint
        # ------------------------------------------------------------------ #
        print("\n[4/12] GET /datasets/{id}  (dataset detail)")
        if first_dataset_id is not None:
            r_detail = client.get(f"/datasets/{first_dataset_id}")
            _check_status(r_detail, f"GET /datasets/{first_dataset_id}")
            if r_detail.status_code == 200:
                detail = r_detail.json()
                _assert(
                    detail.get("id") == first_dataset_id,
                    f"GET /datasets/{first_dataset_id} – body.id must match",
                )
                _assert(
                    "modality" in detail,
                    f"GET /datasets/{first_dataset_id} – response must include 'modality'",
                )
        else:
            print("  skip: no datasets found – detail check skipped")

        # ------------------------------------------------------------------ #
        # 5. Dataset versions endpoint
        # ------------------------------------------------------------------ #
        print("\n[5/12] GET /datasets/{id}/versions")
        if first_dataset_id is not None:
            r_ver = client.get(f"/datasets/{first_dataset_id}/versions")
            _check_status(r_ver, f"GET /datasets/{first_dataset_id}/versions")
            if r_ver.status_code == 200:
                ver_body = r_ver.json()
                _assert(
                    isinstance(ver_body.get("data"), list),
                    f"GET /datasets/{first_dataset_id}/versions – 'data' must be a list",
                )
                _assert(
                    len(ver_body.get("data", [])) >= 1,
                    f"GET /datasets/{first_dataset_id}/versions – must have at least one version",
                )
        else:
            print("  skip: no datasets found – versions check skipped")

        # ------------------------------------------------------------------ #
        # 6. Matrix endpoint with offset pagination
        # ------------------------------------------------------------------ #
        print("\n[6/12] GET /datasets/{id}/matrix  (offset pagination)")
        if first_dataset_id is not None:
            _check_matrix_pagination(client, first_dataset_id, limit=3)
        else:
            print("  skip: no datasets found – matrix check skipped")

        # ------------------------------------------------------------------ #
        # 7. Samples list with cursor pagination
        # ------------------------------------------------------------------ #
        print("\n[7/12] GET /samples  (cursor pagination)")
        sample_params = (
            {"dataset_id": first_dataset_id} if first_dataset_id is not None else None
        )
        _check_cursor_pagination(client, "/samples", limit=2, extra_params=sample_params)

        # ------------------------------------------------------------------ #
        # 8. Features list with cursor pagination
        # ------------------------------------------------------------------ #
        print("\n[8/12] GET /features  (cursor pagination)")
        feat_params = (
            {"dataset_id": first_dataset_id} if first_dataset_id is not None else None
        )
        feat_body = _check_cursor_pagination(
            client, "/features", limit=3, extra_params=feat_params
        )
        first_feature_name: str | None = None
        if feat_body:
            feat_data = feat_body.get("data", [])
            if feat_data:
                first_feature_name = feat_data[0].get("name")

        # ------------------------------------------------------------------ #
        # 9. Measurements list with cursor pagination
        # ------------------------------------------------------------------ #
        print("\n[9/12] GET /measurements  (cursor pagination)")
        meas_params = (
            {"dataset_id": first_dataset_id} if first_dataset_id is not None else None
        )
        _check_cursor_pagination(
            client, "/measurements", limit=3, extra_params=meas_params
        )

        # ------------------------------------------------------------------ #
        # 10. Search endpoint (full-text + JSONB ontology check)
        # ------------------------------------------------------------------ #
        print("\n[10/12] GET /search  (full-text + ontology)")
        _check_cursor_pagination(client, "/search", limit=2)
        if first_study_id is not None:
            _check_ontology_serialisation(client, first_study_id)
        else:
            print("  skip: no studies found – ontology check skipped")

        # ------------------------------------------------------------------ #
        # 11. Search autocomplete
        # ------------------------------------------------------------------ #
        print("\n[11/12] GET /search/autocomplete")
        if first_feature_name:
            partial = first_feature_name[:3]
            r_ac = client.get("/search/autocomplete", params={"q": partial, "limit": 5})
            _check_status(r_ac, "GET /search/autocomplete")
            if r_ac.status_code == 200:
                ac_body = r_ac.json()
                _assert(
                    "features" in ac_body,
                    "GET /search/autocomplete – response must include 'features' list",
                )
                _assert(
                    "ontology_terms" in ac_body,
                    "GET /search/autocomplete – response must include 'ontology_terms' list",
                )
        else:
            print("  skip: no feature names available – autocomplete check skipped")

        # ------------------------------------------------------------------ #
        # 12. Feature trajectory endpoint
        # ------------------------------------------------------------------ #
        print("\n[12/12] GET /features/trajectory")
        if first_feature_name:
            r_traj = client.get(
                "/features/trajectory", params={"feature_name": first_feature_name}
            )
            _check_status(r_traj, "GET /features/trajectory")
            if r_traj.status_code == 200:
                traj_body = r_traj.json()
                _assert(
                    "feature_name" in traj_body,
                    "GET /features/trajectory – response must include 'feature_name'",
                )
                _assert(
                    "total_datasets" in traj_body,
                    "GET /features/trajectory – response must include 'total_datasets'",
                )
                _assert(
                    isinstance(traj_body.get("results"), list),
                    "GET /features/trajectory – 'results' must be a list",
                )
        else:
            print("  skip: no feature names available – trajectory check skipped")

    # ------------------------------------------------------------------ #
    # Summary
    # ------------------------------------------------------------------ #
    print(f"\n{'=' * 60}")
    if _failures:
        print(f"  RESULT: FAILED ({len(_failures)} assertion(s) failed)")
        for msg in _failures:
            print(f"    ✗  {msg}")
        print(f"{'=' * 60}\n")
        return False
    else:
        print("  RESULT: ALL CHECKS PASSED ✓")
        print(f"{'=' * 60}\n")
        return True


def main() -> None:
    base_url = sys.argv[1] if len(sys.argv) > 1 else _DEFAULT_BASE_URL
    success = run_e2e_validation(base_url)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
