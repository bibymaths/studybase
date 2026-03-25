"""
Integration tests for FastAPI endpoints using an in-memory SQLite database.

These tests spin up the full FastAPI application with a mock async SQLite
session, allowing endpoint behaviour to be verified without a running
PostgreSQL instance.
"""
import pytest
from httpx import AsyncClient

import models
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_health(client: AsyncClient):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "timestamp" in body


@pytest.mark.asyncio
async def test_list_studies_empty(client: AsyncClient):
    resp = await client.get("/studies")
    assert resp.status_code == 200
    body = resp.json()
    assert "data" in body
    assert isinstance(body["data"], list)


@pytest.mark.asyncio
async def test_list_studies_with_data(client: AsyncClient, db_session: AsyncSession):
    from datetime import datetime

    study = models.Study(
        name="Test Study",
        description="desc",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/studies")
    assert resp.status_code == 200
    body = resp.json()
    names = [s["name"] for s in body["data"]]
    assert "Test Study" in names


@pytest.mark.asyncio
async def test_list_datasets_empty(client: AsyncClient):
    resp = await client.get("/datasets")
    assert resp.status_code == 200
    assert "data" in resp.json()


@pytest.mark.asyncio
async def test_list_datasets_no_qc_metrics(client: AsyncClient, db_session: AsyncSession):
    """List endpoint must NOT include dataset_qc_metrics to keep responses lean."""
    from datetime import datetime

    study = models.Study(name="QC List Study", created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="QC List Dataset",
        modality="time_series",
        status="ok",
        dataset_qc_metrics={"sparsity_pct": 5.0},
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(dataset)
    await db_session.commit()

    resp = await client.get("/datasets")
    assert resp.status_code == 200
    items = resp.json()["data"]
    item = next(d for d in items if d["name"] == "QC List Dataset")
    assert "status" in item
    assert item["status"] == "ok"
    assert "dataset_qc_metrics" not in item


@pytest.mark.asyncio
async def test_get_dataset_detail_includes_qc_metrics(client: AsyncClient, db_session: AsyncSession):
    """Detail endpoint MUST include dataset_qc_metrics and all fields."""
    from datetime import datetime

    study = models.Study(name="QC Detail Study", created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    db_session.add(study)
    await db_session.flush()

    qc = {"sparsity_pct": 12.5, "n_features": 10}
    dataset = models.Dataset(
        study_id=study.id,
        name="QC Detail Dataset",
        modality="time_series",
        status="ok",
        dataset_qc_metrics=qc,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(dataset)
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == dataset.id
    assert body["status"] == "ok"
    assert body["dataset_qc_metrics"] == qc


@pytest.mark.asyncio
async def test_get_dataset_detail_not_found(client: AsyncClient):
    """Detail endpoint returns 404 for unknown dataset ids."""
    resp = await client.get("/datasets/999999")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_samples_empty(client: AsyncClient):
    resp = await client.get("/samples")
    assert resp.status_code == 200
    assert "data" in resp.json()


@pytest.mark.asyncio
async def test_list_features_empty(client: AsyncClient):
    resp = await client.get("/features")
    assert resp.status_code == 200
    assert "data" in resp.json()


@pytest.mark.asyncio
async def test_list_measurements_empty(client: AsyncClient):
    resp = await client.get("/measurements")
    assert resp.status_code == 200
    assert "data" in resp.json()


@pytest.mark.asyncio
async def test_dataset_matrix_empty(client: AsyncClient):
    resp = await client.get("/datasets/99999/matrix")
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"]["n_samples"] == 0


@pytest.mark.asyncio
async def test_search_no_term(client: AsyncClient):
    resp = await client.post("/search", json={})
    assert resp.status_code == 200
    body = resp.json()
    assert body["samples"] == []
    assert body["features"] == []


@pytest.mark.asyncio
async def test_samples_with_timepoints(client: AsyncClient, db_session: AsyncSession):
    from datetime import datetime

    study = models.Study(
        name="TP Study",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="TP Dataset",
        modality="ptm",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(dataset)
    await db_session.flush()

    tp = models.Timepoint(dataset_id=dataset.id, label="T0", description="zero")
    db_session.add(tp)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        name="Sample_T0",
        sample_type="condition_A",
        timepoint_id=tp.id,
        meta={},
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(sample)
    await db_session.commit()

    resp = await client.get(f"/samples?dataset_id={dataset.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["data"]) >= 1
    sample_data = next(s for s in body["data"] if s["name"] == "Sample_T0")
    assert sample_data["timepoint"] is not None
    assert sample_data["timepoint"]["label"] == "T0"


@pytest.mark.asyncio
async def test_dataset_matrix_with_data(client: AsyncClient, db_session: AsyncSession):
    from datetime import datetime

    study = models.Study(
        name="Matrix Study",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Matrix Dataset",
        modality="rna_seq",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(dataset)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        name="S1",
        sample_type="rna",
        meta={},
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(sample)
    await db_session.flush()

    feature = models.Feature(
        dataset_id=dataset.id,
        name="Gene1",
        feature_type="gene",
        meta={},
    )
    db_session.add(feature)
    await db_session.flush()

    meas = models.Measurement(
        sample_id=sample.id,
        feature_id=feature.id,
        value=42.5,
        unit="TPM",
        measurement_type="rna_tpm",
        created_at=datetime.utcnow(),
    )
    db_session.add(meas)
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/matrix")
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"]["n_samples"] == 1
    assert body["summary"]["n_features"] == 1
    assert body["summary"]["n_measurements"] == 1
    assert body["rows"][0]["feature_name"] == "Gene1"
    assert body["rows"][0]["values"][0] == pytest.approx(42.5)
