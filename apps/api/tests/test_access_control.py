"""
Access control on every write endpoint (issue #31).

Each protected endpoint must:
  * return 403 when the server has no ADMIN_API_KEY configured;
  * return 401 when no bearer token is sent;
  * return 403 when the wrong token is sent;
  * succeed with the right token, and (for writes) leave an audit row that
    records who made the change.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import models
from tests.conftest import ADMIN_TEST_KEY


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


@pytest_asyncio.fixture
async def records(db_session: AsyncSession) -> dict[str, int]:
    """One study with a dataset, a sample, a feature and a measurement."""
    study = models.Study(name="ACL Study", created_at=_now(), updated_at=_now())
    db_session.add(study)
    await db_session.flush()
    dataset = models.Dataset(
        study_id=study.id,
        name="ACL Dataset",
        modality="rna_seq",
        created_at=_now(),
        updated_at=_now(),
    )
    db_session.add(dataset)
    await db_session.flush()
    sample = models.Sample(
        dataset_id=dataset.id,
        name="S1",
        sample_type="t",
        meta={},
        created_at=_now(),
        updated_at=_now(),
    )
    feature = models.Feature(dataset_id=dataset.id, name="G1", feature_type="gene", meta={})
    db_session.add_all([sample, feature])
    await db_session.flush()
    meas = models.Measurement(
        sample_id=sample.id,
        feature_id=feature.id,
        value=1.5,
        created_at=_now(),
    )
    db_session.add(meas)
    await db_session.commit()
    return {"study": study.id, "dataset": dataset.id, "measurement": meas.id}


# (method, path template, json body, audited table or None for reads)
ENDPOINTS = [
    ("DELETE", "/studies/{study}", None, "studies"),
    ("DELETE", "/datasets/{dataset}", None, "datasets"),
    ("DELETE", "/measurements/{measurement}", None, "measurements"),
    ("POST", "/datasets/{dataset}/new-version", None, "datasets"),
    ("PATCH", "/admin/studies/{study}/ontology", {"ontology": {"disease": "MONDO:1"}}, "studies"),
    ("GET", "/admin/curation", None, None),
    ("GET", "/audit-logs", None, None),
]
IDS = [f"{m} {p}" for m, p, _, _ in ENDPOINTS]


async def _call(client: AsyncClient, method: str, path: str, body, headers=None):
    return await client.request(method, path, json=body, headers=headers or {})


@pytest.mark.parametrize(("method", "path", "body", "table"), ENDPOINTS, ids=IDS)
async def test_rejected_when_no_key_configured(client, records, method, path, body, table):
    resp = await _call(
        client, method, path.format(**records), body, {"Authorization": f"Bearer {ADMIN_TEST_KEY}"}
    )
    assert resp.status_code == 403


@pytest.mark.parametrize(("method", "path", "body", "table"), ENDPOINTS, ids=IDS)
async def test_missing_key_is_401(client, admin_key, records, method, path, body, table):
    resp = await _call(client, method, path.format(**records), body)
    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate", "").lower().startswith("bearer")


@pytest.mark.parametrize(("method", "path", "body", "table"), ENDPOINTS, ids=IDS)
async def test_wrong_key_is_403(client, admin_key, records, method, path, body, table):
    resp = await _call(
        client, method, path.format(**records), body, {"Authorization": "Bearer not-the-key"}
    )
    assert resp.status_code == 403


@pytest.mark.parametrize(("method", "path", "body", "table"), ENDPOINTS, ids=IDS)
async def test_right_key_succeeds_and_is_audited(
    admin_client, db_session, records, method, path, body, table
):
    before = (await db_session.execute(select(models.AuditLog.id))).scalars().all()
    resp = await _call(admin_client, method, path.format(**records), body)
    assert resp.status_code == 200, resp.text
    rows = (
        (
            await db_session.execute(
                select(models.AuditLog).where(models.AuditLog.id.notin_(before or [-1]))
            )
        )
        .scalars()
        .all()
    )
    if table is None:
        assert rows == []
        return
    assert [r.table_name for r in rows].count(table) >= 1
    for row in rows:
        assert row.user_id == "admin"
        assert row.operation in {"INSERT", "UPDATE", "DELETE"}


async def test_delete_audit_row_keeps_old_state(admin_client, db_session, records):
    resp = await admin_client.delete(f"/measurements/{records['measurement']}")
    assert resp.status_code == 200
    row = (
        await db_session.execute(
            select(models.AuditLog).where(
                models.AuditLog.table_name == "measurements",
                models.AuditLog.record_id == records["measurement"],
            )
        )
    ).scalar_one()
    assert row.operation == "DELETE"
    assert row.old_data["value"] == 1.5
    assert row.old_data["is_deleted"] is False
    assert row.new_data is None
