"""
Tests for the Curator Dashboard API endpoints:
  GET  /admin/curation
  PATCH /admin/studies/{id}/ontology
"""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import models
from database import get_session
from deps import Principal, current_user
from main import app

# ---------------------------------------------------------------------------
# Module-local client fixture that also bypasses authentication.
#
# This shadows the conftest `client` fixture for all tests in this module so
# that happy-path tests can call the admin endpoints without a real API key.
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_session():
        yield db_session

    async def override_admin():
        return Principal("admin", "admin")

    app.dependency_overrides[get_session] = override_get_session
    # The curation endpoints need the curator role; act as an admin.
    app.dependency_overrides[current_user] = override_admin
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Auth guard tests (use a raw client that does NOT bypass the guard)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_curation_rejects_when_no_key_configured():
    """GET /admin/curation returns 403 when ADMIN_API_KEY is not set."""
    # Auth short-circuits before DB access so no db override is needed.
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        resp = await ac.get("/admin/curation")
    # Not logged in (#46: AUTH_MODE=jwt by default): 401, no longer 403.
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_patch_ontology_rejects_when_no_key_configured():
    """PATCH /admin/studies/{id}/ontology returns 403 when ADMIN_API_KEY is not set."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        resp = await ac.patch(
            "/admin/studies/1/ontology",
            json={"ontology": {"ncbi_taxon_id": 9606}},
        )
    # Not logged in (#46: AUTH_MODE=jwt by default): 401, no longer 403.
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# GET /admin/curation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_curation_empty(client: AsyncClient):
    """Returns an empty list when no studies exist."""
    resp = await client.get("/admin/curation")
    assert resp.status_code == 200
    body = resp.json()
    assert "data" in body
    assert isinstance(body["data"], list)


@pytest.mark.asyncio
async def test_curation_includes_study_and_datasets(client: AsyncClient, db_session: AsyncSession):
    """Each row contains study metadata and its active datasets."""
    study = models.Study(
        name="Curation Study",
        description="desc",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    ds = models.Dataset(
        study_id=study.id,
        name="DS1",
        modality="rna_seq",
        status="ok",
        dataset_qc_metrics={"sparsity_pct": 3.0},
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(ds)
    await db_session.commit()

    resp = await client.get("/admin/curation")
    assert resp.status_code == 200
    rows = resp.json()["data"]
    row = next((r for r in rows if r["name"] == "Curation Study"), None)
    assert row is not None
    assert row["description"] == "desc"
    assert "ontology_completeness" in row
    assert isinstance(row["ontology_completeness"], float)

    dataset_names = [d["name"] for d in row["datasets"]]
    assert "DS1" in dataset_names
    ds_row = next(d for d in row["datasets"] if d["name"] == "DS1")
    assert ds_row["status"] == "ok"
    assert ds_row["dataset_qc_metrics"] == {"sparsity_pct": 3.0}


@pytest.mark.asyncio
async def test_curation_excludes_deleted_studies(client: AsyncClient, db_session: AsyncSession):
    """Soft-deleted studies must not appear in the curation list."""
    study = models.Study(
        name="Deleted Study",
        is_deleted=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/admin/curation")
    assert resp.status_code == 200
    names = [r["name"] for r in resp.json()["data"]]
    assert "Deleted Study" not in names


@pytest.mark.asyncio
async def test_curation_excludes_deleted_datasets(client: AsyncClient, db_session: AsyncSession):
    """Soft-deleted datasets must not appear in the study's dataset list."""
    study = models.Study(
        name="Study With Deleted DS",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    ds_alive = models.Dataset(
        study_id=study.id,
        name="AliveDS",
        modality="rna_seq",
        is_deleted=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    ds_dead = models.Dataset(
        study_id=study.id,
        name="DeadDS",
        modality="rna_seq",
        is_deleted=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([ds_alive, ds_dead])
    await db_session.commit()

    resp = await client.get("/admin/curation")
    assert resp.status_code == 200
    rows = resp.json()["data"]
    row = next((r for r in rows if r["name"] == "Study With Deleted DS"), None)
    assert row is not None
    ds_names = [d["name"] for d in row["datasets"]]
    assert "AliveDS" in ds_names
    assert "DeadDS" not in ds_names


@pytest.mark.asyncio
async def test_curation_excludes_archived_datasets(client: AsyncClient, db_session: AsyncSession):
    """Archived datasets must not appear in the study's dataset list."""
    study = models.Study(
        name="Study With Archived DS",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    ds_active = models.Dataset(
        study_id=study.id,
        name="ActiveDS",
        modality="rna_seq",
        is_deleted=False,
        is_archived=False,
        version=2,
        version_tag="v2",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    ds_archived = models.Dataset(
        study_id=study.id,
        name="ArchivedDS",
        modality="rna_seq",
        is_deleted=False,
        is_archived=True,
        version=1,
        version_tag="v1",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([ds_active, ds_archived])
    await db_session.commit()

    resp = await client.get("/admin/curation")
    assert resp.status_code == 200
    rows = resp.json()["data"]
    row = next((r for r in rows if r["name"] == "Study With Archived DS"), None)
    assert row is not None
    ds_names = [d["name"] for d in row["datasets"]]
    assert "ActiveDS" in ds_names
    assert "ArchivedDS" not in ds_names


@pytest.mark.asyncio
async def test_curation_ontology_completeness_zero(client: AsyncClient, db_session: AsyncSession):
    """A study with no ontology gets completeness 0.0."""
    study = models.Study(
        name="No Ontology Study",
        ontology=None,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/admin/curation")
    assert resp.status_code == 200
    rows = resp.json()["data"]
    row = next((r for r in rows if r["name"] == "No Ontology Study"), None)
    assert row is not None
    assert row["ontology_completeness"] == 0.0


@pytest.mark.asyncio
async def test_curation_ontology_completeness_partial(
    client: AsyncClient, db_session: AsyncSession
):
    """A study with 2 of 4 expected keys gets completeness 0.5."""
    study = models.Study(
        name="Partial Ontology Study",
        ontology={"ncbi_taxon_id": 9606, "disease": "MONDO:0005148"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/admin/curation")
    assert resp.status_code == 200
    rows = resp.json()["data"]
    row = next((r for r in rows if r["name"] == "Partial Ontology Study"), None)
    assert row is not None
    assert row["ontology_completeness"] == 0.5


@pytest.mark.asyncio
async def test_curation_ontology_completeness_full(client: AsyncClient, db_session: AsyncSession):
    """A study with all 4 expected keys gets completeness 1.0."""
    study = models.Study(
        name="Full Ontology Study",
        ontology={
            "ncbi_taxon_id": 9606,
            "disease": "MONDO:0005148",
            "tissue": "pancreas",
            "cell_type": "beta cell",
        },
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/admin/curation")
    assert resp.status_code == 200
    rows = resp.json()["data"]
    row = next((r for r in rows if r["name"] == "Full Ontology Study"), None)
    assert row is not None
    assert row["ontology_completeness"] == 1.0


# ---------------------------------------------------------------------------
# PATCH /admin/studies/{id}/ontology
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_patch_ontology_success(client: AsyncClient, db_session: AsyncSession):
    """PATCH replaces the study ontology and returns updated completeness."""
    study = models.Study(
        name="Patchable Study",
        ontology=None,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    new_ont = {"ncbi_taxon_id": 10090, "disease": "MONDO:0005090"}
    resp = await client.patch(
        f"/admin/studies/{study.id}/ontology",
        json={"ontology": new_ont},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == study.id
    assert body["ontology"] == new_ont
    assert body["ontology_completeness"] == 0.5


@pytest.mark.asyncio
async def test_patch_ontology_not_found(client: AsyncClient):
    """Returns 404 for an unknown study id."""
    resp = await client.patch(
        "/admin/studies/999999/ontology",
        json={"ontology": {"ncbi_taxon_id": 9606}},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_patch_ontology_full_completeness(client: AsyncClient, db_session: AsyncSession):
    """PATCH with all 4 expected keys results in completeness 1.0."""
    study = models.Study(
        name="Full Patch Study",
        ontology={"ncbi_taxon_id": 9606},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    full_ont = {
        "ncbi_taxon_id": 9606,
        "disease": "MONDO:0005148",
        "tissue": "liver",
        "cell_type": "hepatocyte",
    }
    resp = await client.patch(
        f"/admin/studies/{study.id}/ontology",
        json={"ontology": full_ont},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ontology_completeness"] == 1.0
    assert body["ontology"] == full_ont


@pytest.mark.asyncio
async def test_patch_ontology_persists(client: AsyncClient, db_session: AsyncSession):
    """Updated ontology is visible in a subsequent GET /admin/curation call."""
    study = models.Study(
        name="Persist Test Study",
        ontology=None,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    patch_resp = await client.patch(
        f"/admin/studies/{study.id}/ontology",
        json={"ontology": {"ncbi_taxon_id": 9606, "tissue": "lung"}},
    )
    assert patch_resp.status_code == 200

    curation_resp = await client.get("/admin/curation")
    rows = curation_resp.json()["data"]
    row = next((r for r in rows if r["name"] == "Persist Test Study"), None)
    assert row is not None
    assert row["ontology"]["ncbi_taxon_id"] == 9606
    assert row["ontology"]["tissue"] == "lung"


# ---------------------------------------------------------------------------
# Completeness counts the manifest's ontology keys too
# ---------------------------------------------------------------------------


def test_completeness_counts_manifest_keys():
    """An ingested study stores disease_mondo / tissue_bto / cell_type_cl."""
    from routers.curation import _ontology_completeness

    manifest_style = {
        "ncbi_taxon_id": 9606,
        "disease_mondo": "MONDO:0005148",
        "tissue_bto": "BTO:0000759",
        "cell_type_cl": "CL:0000236",
    }
    assert _ontology_completeness(manifest_style) == 1.0
    assert _ontology_completeness({"ncbi_taxon_id": 9606, "tissue_bto": "BTO:0000759"}) == 0.5


def test_completeness_counts_each_concept_once():
    from routers.curation import _ontology_completeness

    both = {"ncbi_taxon_id": 9606, "disease": "T2D", "disease_mondo": "MONDO:0005148"}
    assert _ontology_completeness(both) == 0.5


def test_completeness_ignores_null_values():
    from routers.curation import _ontology_completeness

    assert _ontology_completeness({"ncbi_taxon_id": 9606, "tissue_bto": None}) == 0.25
