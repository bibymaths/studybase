"""
Integration tests for FastAPI endpoints using an in-memory SQLite database.

These tests spin up the full FastAPI application with a mock async SQLite
session, allowing endpoint behaviour to be verified without a running
PostgreSQL instance.
"""
import sys
import os
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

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
async def test_create_job_invalid_type(client: AsyncClient):
    resp = await client.post(
        "/jobs",
        json={
            "job_type": "invalid_type",
            "input_sequence_a": "ACGT",
            "input_sequence_b": "TGCA",
        },
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_create_job_valid(client: AsyncClient):
    # Patch the background job runner so it does not attempt a real DB connection.
    with patch("jobs.run_alignment_job", new_callable=AsyncMock):
        resp = await client.post(
            "/jobs",
            json={
                "job_type": "lcs",
                "input_sequence_a": "ACGT",
                "input_sequence_b": "TGCA",
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    assert "id" in body
    assert body["job_type"] == "lcs"
    assert body["status"] == "queued"
    # logs field must NOT be in the basic Job response
    assert body.get("logs") is None


@pytest.mark.asyncio
async def test_get_job_not_found(client: AsyncClient):
    resp = await client.get("/jobs/99999")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_job_detail(client: AsyncClient, db_session: AsyncSession):
    from datetime import datetime

    job = models.Job(
        job_type="global_alignment",
        status="completed",
        created_at=datetime.utcnow(),
    )
    db_session.add(job)
    await db_session.commit()

    resp = await client.get(f"/jobs/{job.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == job.id
    assert body["status"] == "completed"
    assert "logs" in body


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
