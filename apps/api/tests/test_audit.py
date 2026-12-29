"""
Tests for soft-delete functionality and audit log model/endpoint.

Soft-delete behaviour (is_deleted flag) is fully testable with the in-memory
SQLite backend used in the test suite.

The API writes audit rows itself for every write it makes (see
test_access_control.py).  Here we also insert AuditLog rows directly via the
ORM, as the PostgreSQL trigger does for writes made outside the API, to
exercise the model and the /audit-logs read endpoint.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import models


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _create_study(db: AsyncSession, name: str = "Audit Study") -> models.Study:
    study = models.Study(
        name=name,
        description="for audit tests",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
        is_deleted=False,
    )
    db.add(study)
    await db.flush()
    return study


async def _create_dataset(db: AsyncSession, study_id: int) -> models.Dataset:
    dataset = models.Dataset(
        study_id=study_id,
        name="Audit Dataset",
        modality="rna_seq",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
        is_deleted=False,
    )
    db.add(dataset)
    await db.flush()
    return dataset


async def _create_measurement(
    db: AsyncSession, sample_id: int, feature_id: int
) -> models.Measurement:
    meas = models.Measurement(
        sample_id=sample_id,
        feature_id=feature_id,
        value=1.0,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        is_deleted=False,
    )
    db.add(meas)
    await db.flush()
    return meas


# ---------------------------------------------------------------------------
# Soft-delete: Study
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_soft_delete_study(admin_client: AsyncClient, db_session: AsyncSession):
    study = await _create_study(db_session)
    await db_session.commit()

    # Confirm it appears in list (use cursor to page directly to this study)
    resp = await admin_client.get("/studies", params={"cursor": study.id - 1, "limit": 1})
    assert resp.status_code == 200
    ids = [s["id"] for s in resp.json()["data"]]
    assert study.id in ids

    # Soft-delete
    resp = await admin_client.delete(f"/studies/{study.id}")
    assert resp.status_code == 200
    assert resp.json()["deleted"] is True

    # Confirm it is hidden from list
    resp = await admin_client.get("/studies", params={"cursor": study.id - 1, "limit": 1})
    assert resp.status_code == 200
    ids = [s["id"] for s in resp.json()["data"]]
    assert study.id not in ids


@pytest.mark.asyncio
async def test_soft_delete_study_twice(admin_client: AsyncClient, db_session: AsyncSession):
    """Attempting to soft-delete an already-deleted study should return 404."""
    study = await _create_study(db_session, name="Delete Twice Study")
    await db_session.commit()

    await admin_client.delete(f"/studies/{study.id}")
    resp = await admin_client.delete(f"/studies/{study.id}")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_soft_delete_study_not_found(admin_client: AsyncClient):
    resp = await admin_client.delete("/studies/99999999")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Soft-delete: Dataset
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_soft_delete_dataset(admin_client: AsyncClient, db_session: AsyncSession):
    study = await _create_study(db_session, name="Dataset Delete Study")
    dataset = await _create_dataset(db_session, study.id)
    await db_session.commit()

    # Visible before delete
    resp = await admin_client.get(f"/datasets?study_id={study.id}")
    assert resp.status_code == 200
    ids = [d["id"] for d in resp.json()["data"]]
    assert dataset.id in ids

    # Soft-delete
    resp = await admin_client.delete(f"/datasets/{dataset.id}")
    assert resp.status_code == 200
    assert resp.json()["deleted"] is True

    # Hidden after delete
    resp = await admin_client.get(f"/datasets?study_id={study.id}")
    assert resp.status_code == 200
    ids = [d["id"] for d in resp.json()["data"]]
    assert dataset.id not in ids


@pytest.mark.asyncio
async def test_soft_delete_dataset_not_found(admin_client: AsyncClient):
    resp = await admin_client.delete("/datasets/99999999")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_soft_delete_dataset_twice(admin_client: AsyncClient, db_session: AsyncSession):
    """Attempting to soft-delete an already-deleted dataset should return 404."""
    study = await _create_study(db_session, name="Dataset Delete Twice Study")
    dataset = await _create_dataset(db_session, study.id)
    await db_session.commit()

    await admin_client.delete(f"/datasets/{dataset.id}")
    resp = await admin_client.delete(f"/datasets/{dataset.id}")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Soft-delete: Measurement
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_soft_delete_measurement(admin_client: AsyncClient, db_session: AsyncSession):
    study = await _create_study(db_session, name="Meas Delete Study")
    dataset = await _create_dataset(db_session, study.id)

    sample = models.Sample(
        dataset_id=dataset.id,
        name="MeasSample",
        sample_type="test",
        meta={},
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db_session.add(sample)
    await db_session.flush()

    feature = models.Feature(
        dataset_id=dataset.id,
        name="MeasGene",
        feature_type="gene",
        meta={},
    )
    db_session.add(feature)
    await db_session.flush()

    meas = await _create_measurement(db_session, sample.id, feature.id)
    await db_session.commit()

    # Visible before delete
    resp = await admin_client.get(f"/measurements?sample_id={sample.id}")
    assert resp.status_code == 200
    ids = [m["id"] for m in resp.json()["data"]]
    assert meas.id in ids

    # Soft-delete
    resp = await admin_client.delete(f"/measurements/{meas.id}")
    assert resp.status_code == 200
    assert resp.json()["deleted"] is True

    # Hidden after delete
    resp = await admin_client.get(f"/measurements?sample_id={sample.id}")
    assert resp.status_code == 200
    ids = [m["id"] for m in resp.json()["data"]]
    assert meas.id not in ids


@pytest.mark.asyncio
async def test_soft_delete_measurement_not_found(admin_client: AsyncClient):
    resp = await admin_client.delete("/measurements/99999999")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_soft_delete_measurement_twice(admin_client: AsyncClient, db_session: AsyncSession):
    """Attempting to soft-delete an already-deleted measurement should return 404."""
    study = await _create_study(db_session, name="Meas Delete Twice Study")
    dataset = await _create_dataset(db_session, study.id)

    sample = models.Sample(
        dataset_id=dataset.id,
        name="MeasTwiceSample",
        sample_type="test",
        meta={},
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db_session.add(sample)
    await db_session.flush()

    feature = models.Feature(
        dataset_id=dataset.id,
        name="MeasTwiceGene",
        feature_type="gene",
        meta={},
    )
    db_session.add(feature)
    await db_session.flush()

    meas = await _create_measurement(db_session, sample.id, feature.id)
    await db_session.commit()

    await admin_client.delete(f"/measurements/{meas.id}")
    resp = await admin_client.delete(f"/measurements/{meas.id}")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Audit log endpoint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_audit_logs_empty(admin_client: AsyncClient):
    resp = await admin_client.get("/audit-logs")
    assert resp.status_code == 200
    body = resp.json()
    assert "data" in body
    assert isinstance(body["data"], list)


@pytest.mark.asyncio
async def test_audit_log_model_and_endpoint(admin_client: AsyncClient, db_session: AsyncSession):
    """Insert AuditLog entries directly (simulating what the PG trigger does)
    and verify the /audit-logs endpoint returns them correctly.

    The trigger records soft-deletes (UPDATE where is_deleted flips false → true)
    as operation='DELETE', matching what these test rows represent.
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # INSERT entry
    log_insert = models.AuditLog(
        table_name="studies",
        record_id=999,
        operation="INSERT",
        old_data=None,
        new_data={"id": 999, "name": "Trigger Study"},
        changed_at=now,
        user_id="user_42",
    )
    db_session.add(log_insert)

    # UPDATE entry
    log_update = models.AuditLog(
        table_name="studies",
        record_id=999,
        operation="UPDATE",
        old_data={"id": 999, "name": "Trigger Study"},
        new_data={"id": 999, "name": "Renamed Study"},
        changed_at=now,
        user_id="user_42",
    )
    db_session.add(log_update)

    # DELETE / soft-delete entry
    log_delete = models.AuditLog(
        table_name="studies",
        record_id=999,
        operation="DELETE",
        old_data={"id": 999, "name": "Renamed Study"},
        new_data=None,
        changed_at=now,
        user_id="user_42",
    )
    db_session.add(log_delete)
    await db_session.commit()

    # Filter by table_name
    resp = await admin_client.get("/audit-logs?table_name=studies&record_id=999")
    assert resp.status_code == 200
    entries = resp.json()["data"]
    ops = {e["operation"] for e in entries}
    assert {"INSERT", "UPDATE", "DELETE"}.issubset(ops)

    # Verify field values on INSERT entry
    insert_entry = next(e for e in entries if e["operation"] == "INSERT")
    assert insert_entry["table_name"] == "studies"
    assert insert_entry["record_id"] == 999
    assert insert_entry["user_id"] == "user_42"
    assert insert_entry["old_data"] is None
    assert insert_entry["new_data"]["name"] == "Trigger Study"

    # Verify UPDATE entry
    update_entry = next(e for e in entries if e["operation"] == "UPDATE")
    assert update_entry["old_data"]["name"] == "Trigger Study"
    assert update_entry["new_data"]["name"] == "Renamed Study"


@pytest.mark.asyncio
async def test_audit_log_filter_by_table(admin_client: AsyncClient, db_session: AsyncSession):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    log = models.AuditLog(
        table_name="datasets",
        record_id=888,
        operation="INSERT",
        old_data=None,
        new_data={"id": 888, "name": "DS"},
        changed_at=now,
    )
    db_session.add(log)
    await db_session.commit()

    resp = await admin_client.get("/audit-logs?table_name=datasets")
    assert resp.status_code == 200
    entries = resp.json()["data"]
    assert all(e["table_name"] == "datasets" for e in entries)
