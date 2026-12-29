"""
Integration tests for FastAPI endpoints using an in-memory SQLite database.

These tests spin up the full FastAPI application with a mock async SQLite
session, allowing endpoint behaviour to be verified without a running
PostgreSQL instance.
"""

from datetime import UTC

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import models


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
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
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

    study = models.Study(
        name="QC List Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="QC List Dataset",
        modality="time_series",
        status="ok",
        dataset_qc_metrics={"sparsity_pct": 5.0},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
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
async def test_get_dataset_detail_includes_qc_metrics(
    client: AsyncClient, db_session: AsyncSession
):
    """Detail endpoint MUST include dataset_qc_metrics and all fields."""
    from datetime import datetime

    study = models.Study(
        name="QC Detail Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    qc = {"sparsity_pct": 12.5, "n_features": 10}
    dataset = models.Dataset(
        study_id=study.id,
        name="QC Detail Dataset",
        modality="time_series",
        status="ok",
        dataset_qc_metrics=qc,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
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
    assert body["timepoints"] == []
    assert body["features"] == []
    assert body["samples"] == []
    assert body["measurements"] == []
    assert body["pagination"]["total_features"] == 0
    assert body["pagination"]["next_offset"] is None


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
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="TP Dataset",
        modality="ptm",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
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
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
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
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Matrix Dataset",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        name="S1",
        sample_type="rna",
        meta={},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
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
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(meas)
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/matrix")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["features"]) == 1
    assert body["features"][0]["name"] == "Gene1"
    assert len(body["samples"]) == 1
    assert body["samples"][0]["name"] == "S1"
    # flat 1D array: 1 feature × 1 sample
    assert len(body["measurements"]) == 1
    assert body["measurements"][0] == pytest.approx(42.5)
    assert body["pagination"]["total_features"] == 1
    assert body["pagination"]["next_offset"] is None


@pytest.mark.asyncio
async def test_dataset_matrix_pagination(client: AsyncClient, db_session: AsyncSession):
    """offset/limit paginates over the feature axis."""
    from datetime import datetime

    study = models.Study(
        name="Matrix Pag Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Matrix Pag Dataset",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        name="SPag1",
        sample_type="rna",
        meta={},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(sample)
    await db_session.flush()

    features = []
    for i in range(5):
        f = models.Feature(dataset_id=dataset.id, name=f"FPag{i}", feature_type="gene")
        db_session.add(f)
        features.append(f)
    await db_session.flush()

    for f in features:
        db_session.add(
            models.Measurement(
                sample_id=sample.id,
                feature_id=f.id,
                value=float(f.id),
                created_at=datetime.now(UTC).replace(tzinfo=None),
            )
        )
    await db_session.commit()

    # Page 1: limit=2, offset=0
    resp = await client.get(f"/datasets/{dataset.id}/matrix?limit=2&offset=0")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["features"]) == 2
    assert body["pagination"]["limit"] == 2
    assert body["pagination"]["offset"] == 0
    assert body["pagination"]["total_features"] == 5
    assert body["pagination"]["next_offset"] == 2

    # Page 2: limit=2, offset=2
    resp2 = await client.get(f"/datasets/{dataset.id}/matrix?limit=2&offset=2")
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert len(body2["features"]) == 2
    assert body2["pagination"]["next_offset"] == 4

    # Page 3: limit=2, offset=4 – last page, one feature left
    resp3 = await client.get(f"/datasets/{dataset.id}/matrix?limit=2&offset=4")
    assert resp3.status_code == 200
    body3 = resp3.json()
    assert len(body3["features"]) == 1
    assert body3["pagination"]["next_offset"] is None


@pytest.mark.asyncio
async def test_dataset_matrix_feature_ids_filter(client: AsyncClient, db_session: AsyncSession):
    """feature_ids restricts the returned features and measurements."""
    from datetime import datetime

    study = models.Study(
        name="Matrix FID Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Matrix FID Dataset",
        modality="ptm",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        name="SFID1",
        sample_type="protein",
        meta={},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(sample)
    await db_session.flush()

    fa = models.Feature(dataset_id=dataset.id, name="ProtA", feature_type="protein")
    fb = models.Feature(dataset_id=dataset.id, name="ProtB", feature_type="protein")
    db_session.add_all([fa, fb])
    await db_session.flush()

    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=fa.id,
            value=1.1,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=fb.id,
            value=2.2,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    # Request only feature A
    resp = await client.get(f"/datasets/{dataset.id}/matrix?feature_ids={fa.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["features"]) == 1
    assert body["features"][0]["name"] == "ProtA"
    assert len(body["measurements"]) == 1
    assert body["measurements"][0] == pytest.approx(1.1)
    assert body["pagination"]["total_features"] == 1


@pytest.mark.asyncio
async def test_dataset_matrix_sparse_nulls(client: AsyncClient, db_session: AsyncSession):
    """Missing measurements appear as null in the flat measurements array."""
    from datetime import datetime

    study = models.Study(
        name="Sparse Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Sparse Dataset",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    s1 = models.Sample(
        dataset_id=dataset.id,
        name="Sp1",
        sample_type="rna",
        meta={},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    s2 = models.Sample(
        dataset_id=dataset.id,
        name="Sp2",
        sample_type="rna",
        meta={},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([s1, s2])
    await db_session.flush()

    feat = models.Feature(dataset_id=dataset.id, name="GX", feature_type="gene")
    db_session.add(feat)
    await db_session.flush()

    # Only measure for s1; s2 is missing → should be null
    db_session.add(
        models.Measurement(
            sample_id=s1.id,
            feature_id=feat.id,
            value=7.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/matrix")
    assert resp.status_code == 200
    body = resp.json()
    # 1 feature × 2 samples → 2 entries
    assert len(body["measurements"]) == 2
    # The two samples are ordered by id; s1 < s2
    s1_idx = next(i for i, s in enumerate(body["samples"]) if s["name"] == "Sp1")
    s2_idx = next(i for i, s in enumerate(body["samples"]) if s["name"] == "Sp2")
    assert body["measurements"][s1_idx] == pytest.approx(7.0)
    assert body["measurements"][s2_idx] is None


@pytest.mark.asyncio
async def test_dataset_matrix_2x2_indexing(client: AsyncClient, db_session: AsyncSession):
    """2 features × 2 samples – validates measurements[i*n_samples+j] indexing contract."""
    from datetime import datetime

    study = models.Study(
        name="2x2 Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="2x2 Dataset",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    sa = models.Sample(
        dataset_id=dataset.id,
        name="SA",
        sample_type="rna",
        meta={},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    sb = models.Sample(
        dataset_id=dataset.id,
        name="SB",
        sample_type="rna",
        meta={},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([sa, sb])
    await db_session.flush()

    fa = models.Feature(dataset_id=dataset.id, name="GA", feature_type="gene")
    fb = models.Feature(dataset_id=dataset.id, name="GB", feature_type="gene")
    db_session.add_all([fa, fb])
    await db_session.flush()

    # Full 2×2 grid with distinct values so we can verify exact placement.
    # GA × SA = 1.0,  GA × SB = 2.0
    # GB × SA = 3.0,  GB × SB = 4.0
    db_session.add(
        models.Measurement(
            sample_id=sa.id,
            feature_id=fa.id,
            value=1.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=sb.id,
            feature_id=fa.id,
            value=2.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=sa.id,
            feature_id=fb.id,
            value=3.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=sb.id,
            feature_id=fb.id,
            value=4.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/matrix")
    assert resp.status_code == 200
    body = resp.json()

    features = body["features"]
    samples = body["samples"]
    meas = body["measurements"]

    assert len(features) == 2
    assert len(samples) == 2
    # 2 features × 2 samples → 4 entries in feature-major order
    assert len(meas) == 4

    fi = {f["name"]: i for i, f in enumerate(features)}
    si = {s["name"]: i for i, s in enumerate(samples)}
    n_samples = len(samples)

    def get_measurement(feature_name: str, sample_name: str):
        return meas[fi[feature_name] * n_samples + si[sample_name]]

    assert get_measurement("GA", "SA") == pytest.approx(1.0)
    assert get_measurement("GA", "SB") == pytest.approx(2.0)
    assert get_measurement("GB", "SA") == pytest.approx(3.0)
    assert get_measurement("GB", "SB") == pytest.approx(4.0)


@pytest.mark.asyncio
async def test_dataset_matrix_measurement_type_filters_features(
    client: AsyncClient, db_session: AsyncSession
):
    """measurement_type filters feature count and feature slice, not just measurements."""
    from datetime import datetime

    study = models.Study(
        name="MT Filter Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="MT Filter Dataset",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        name="SMT",
        sample_type="rna",
        meta={},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(sample)
    await db_session.flush()

    # fa has only tpm measurements; fb has only count measurements
    fa = models.Feature(dataset_id=dataset.id, name="GeneTPM", feature_type="gene")
    fb = models.Feature(dataset_id=dataset.id, name="GeneCnt", feature_type="gene")
    db_session.add_all([fa, fb])
    await db_session.flush()

    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=fa.id,
            value=5.5,
            measurement_type="rna_tpm",
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=fb.id,
            value=100.0,
            measurement_type="rna_count",
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    # Filter by tpm – should return only fa, total_features=1
    resp = await client.get(f"/datasets/{dataset.id}/matrix?measurement_type=rna_tpm")
    assert resp.status_code == 200
    body = resp.json()
    assert body["pagination"]["total_features"] == 1
    assert len(body["features"]) == 1
    assert body["features"][0]["name"] == "GeneTPM"
    assert len(body["measurements"]) == 1
    assert body["measurements"][0] == pytest.approx(5.5)


# ---------------------------------------------------------------------------
# Dataset versioning tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_datasets_excludes_archived_by_default(
    client: AsyncClient, db_session: AsyncSession
):
    """list_datasets must not return archived datasets unless explicitly requested."""
    from datetime import datetime

    study = models.Study(
        name="Versioning Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    archived = models.Dataset(
        study_id=study.id,
        name="Archived DS",
        modality="rna_seq",
        version=1,
        version_tag="v1",
        is_archived=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    latest = models.Dataset(
        study_id=study.id,
        name="Latest DS",
        modality="rna_seq",
        version=2,
        version_tag="v2",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([archived, latest])
    await db_session.commit()

    resp = await client.get("/datasets")
    assert resp.status_code == 200
    names = [d["name"] for d in resp.json()["data"]]
    assert "Latest DS" in names
    assert "Archived DS" not in names


@pytest.mark.asyncio
async def test_list_datasets_include_archived(client: AsyncClient, db_session: AsyncSession):
    """include_archived=true returns both archived and non-archived datasets."""
    from datetime import datetime

    study = models.Study(
        name="Arch All Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    archived = models.Dataset(
        study_id=study.id,
        name="Arch All Archived",
        modality="ptm",
        version=1,
        version_tag="v1",
        is_archived=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    active = models.Dataset(
        study_id=study.id,
        name="Arch All Active",
        modality="ptm",
        version=2,
        version_tag="v2",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([archived, active])
    await db_session.commit()

    resp = await client.get("/datasets?include_archived=true")
    assert resp.status_code == 200
    names = [d["name"] for d in resp.json()["data"]]
    assert "Arch All Archived" in names
    assert "Arch All Active" in names


@pytest.mark.asyncio
async def test_list_datasets_filter_by_version_tag(client: AsyncClient, db_session: AsyncSession):
    """version_tag query param returns datasets with that tag including archived ones."""
    from datetime import datetime

    study = models.Study(
        name="Tag Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    v1 = models.Dataset(
        study_id=study.id,
        name="Tag DS",
        modality="time_series",
        version=1,
        version_tag="v1",
        is_archived=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    v2 = models.Dataset(
        study_id=study.id,
        name="Tag DS",
        modality="time_series",
        version=2,
        version_tag="v2",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([v1, v2])
    await db_session.commit()

    resp = await client.get("/datasets?version_tag=v1")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert any(d["version_tag"] == "v1" for d in data)
    assert all(d["version_tag"] == "v1" for d in data if d["name"] == "Tag DS")


@pytest.mark.asyncio
async def test_create_new_version_increments_version_and_archives_old(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """POST /datasets/{id}/new-version creates v2, archives v1, inherits metadata, clears QC."""
    from datetime import datetime

    study = models.Study(
        name="Version Up Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    ds = models.Dataset(
        study_id=study.id,
        name="Versioned DS",
        description="original",
        modality="rna_seq",
        time_unit="hours",
        status="ok",
        dataset_qc_metrics={"sparsity_pct": 5.0},
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(ds)
    await db_session.commit()

    resp = await admin_client.post(f"/datasets/{ds.id}/new-version")
    assert resp.status_code == 200
    body = resp.json()
    assert body["version"] == 2
    assert body["version_tag"] == "v2"
    assert body["is_archived"] is False
    assert body["previous_version_id"] == ds.id
    assert body["name"] == "Versioned DS"
    assert body["description"] == "original"
    assert body["modality"] == "rna_seq"
    assert body["time_unit"] == "hours"
    # status and qc_metrics must be cleared so they don't mislead clients
    assert body["status"] is None
    assert body["dataset_qc_metrics"] is None

    # Old version must now be archived.
    await db_session.refresh(ds)
    assert ds.is_archived is True


@pytest.mark.asyncio
async def test_create_new_version_not_found(admin_client: AsyncClient):
    """POST /datasets/{id}/new-version returns 404 for unknown dataset."""
    resp = await admin_client.post("/datasets/999999/new-version")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_create_new_version_already_archived(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """POST /datasets/{id}/new-version returns 404 when dataset is already archived."""
    from datetime import datetime

    study = models.Study(
        name="Already Arch Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    ds = models.Dataset(
        study_id=study.id,
        name="Already Archived DS",
        modality="ptm",
        version=1,
        version_tag="v1",
        is_archived=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(ds)
    await db_session.commit()

    resp = await admin_client.post(f"/datasets/{ds.id}/new-version")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_dataset_versions(client: AsyncClient, db_session: AsyncSession):
    """GET /datasets/{id}/versions returns all versions in the lineage without QC metrics."""
    from datetime import datetime

    study = models.Study(
        name="Versions List Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    v1 = models.Dataset(
        study_id=study.id,
        name="Chain DS",
        modality="rna_seq",
        version=1,
        version_tag="v1",
        is_archived=True,
        dataset_qc_metrics={"sparsity_pct": 2.0},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(v1)
    await db_session.flush()

    v2 = models.Dataset(
        study_id=study.id,
        name="Chain DS",
        modality="rna_seq",
        version=2,
        version_tag="v2",
        is_archived=False,
        previous_version_id=v1.id,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(v2)
    await db_session.commit()

    # Query versions from the latest.
    resp = await client.get(f"/datasets/{v2.id}/versions")
    assert resp.status_code == 200
    versions = resp.json()["data"]
    assert len(versions) == 2
    assert versions[0]["version_tag"] == "v1"
    assert versions[1]["version_tag"] == "v2"
    # Versions list uses schemas.Dataset (no QC payload).
    assert "dataset_qc_metrics" not in versions[0]

    # Query versions from the archived v1 gives the same result.
    resp2 = await client.get(f"/datasets/{v1.id}/versions")
    assert resp2.status_code == 200
    versions2 = resp2.json()["data"]
    assert len(versions2) == 2


@pytest.mark.asyncio
async def test_create_new_version_conflict_409(admin_client: AsyncClient, db_session: AsyncSession):
    """POST /datasets/{id}/new-version returns 409 when a successor already exists.

    Simulates a race condition: a concurrent request already created a successor
    for the same dataset (violating the unique index on previous_version_id)
    while the current dataset is still not yet archived.
    """
    from datetime import datetime

    study = models.Study(
        name="Conflict Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    # v1 is the active (non-archived) dataset we'll attempt to version.
    v1 = models.Dataset(
        study_id=study.id,
        name="Conflict DS",
        modality="rna_seq",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(v1)
    await db_session.flush()

    # Simulate a concurrent request that already inserted a successor for v1.
    v2_existing = models.Dataset(
        study_id=study.id,
        name="Conflict DS",
        modality="rna_seq",
        version=2,
        version_tag="v2",
        is_archived=False,
        previous_version_id=v1.id,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(v2_existing)
    await db_session.commit()

    # v1 is not archived yet (the concurrent insert bypassed the endpoint), so
    # the endpoint will find it and attempt another insert → unique violation → 409.
    resp = await admin_client.post(f"/datasets/{v1.id}/new-version")
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_dataset_schema_includes_versioning_fields(
    client: AsyncClient, db_session: AsyncSession
):
    """Dataset list and detail responses include version, version_tag, is_archived fields."""
    from datetime import datetime

    study = models.Study(
        name="Schema Fields Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    ds = models.Dataset(
        study_id=study.id,
        name="Schema Fields DS",
        modality="ptm",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(ds)
    await db_session.commit()

    resp = await client.get("/datasets")
    assert resp.status_code == 200
    item = next(d for d in resp.json()["data"] if d["name"] == "Schema Fields DS")
    assert item["version"] == 1
    assert item["version_tag"] == "v1"
    assert item["is_archived"] is False

    resp2 = await client.get(f"/datasets/{ds.id}")
    assert resp2.status_code == 200
    body = resp2.json()
    assert body["version"] == 1
    assert body["version_tag"] == "v1"
    assert body["is_archived"] is False


# ---------------------------------------------------------------------------
# GET /search – semantic study search
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_search_no_params_returns_all_studies(
    client: AsyncClient, db_session: AsyncSession
):
    """GET /search with no params returns all non-deleted studies as summaries."""
    from datetime import datetime

    study = models.Study(
        name="Search Empty Params Study",
        description="Some description",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/search")
    assert resp.status_code == 200
    body = resp.json()
    assert "data" in body
    assert "next_cursor" in body
    names = [s["name"] for s in body["data"]]
    assert "Search Empty Params Study" in names


@pytest.mark.asyncio
async def test_get_search_summary_fields(client: AsyncClient, db_session: AsyncSession):
    """StudySummary contains lightweight fields and omits heavy ones like publication/is_deleted."""
    from datetime import datetime

    study = models.Study(
        name="Summary Fields Study",
        description="Desc for summary",
        ontology={"ncbi_taxon_id": 9606},
        accessions={"geo": "GSE12345"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/search")
    assert resp.status_code == 200
    item = next((s for s in resp.json()["data"] if s["name"] == "Summary Fields Study"), None)
    assert item is not None
    # Required lightweight fields
    assert "id" in item
    assert "name" in item
    assert item["description"] == "Desc for summary"
    assert item["ontology"] == {"ncbi_taxon_id": 9606}
    assert item["accessions"] == {"geo": "GSE12345"}
    assert "created_at" in item
    # Heavy / internal fields must NOT appear
    assert "publication" not in item
    assert "is_deleted" not in item
    assert "updated_at" not in item


@pytest.mark.asyncio
async def test_get_search_fulltext_matches_name(client: AsyncClient, db_session: AsyncSession):
    """?q= filters studies whose name contains the search term (SQLite ILIKE fallback)."""
    from datetime import datetime

    study_match = models.Study(
        name="Alzheimer Disease Cohort",
        description="Longitudinal proteomics study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    study_no_match = models.Study(
        name="Unrelated Dataset XYZ",
        description="Nothing relevant",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([study_match, study_no_match])
    await db_session.commit()

    resp = await client.get("/search?q=alzheimer")
    assert resp.status_code == 200
    names = [s["name"] for s in resp.json()["data"]]
    assert "Alzheimer Disease Cohort" in names
    assert "Unrelated Dataset XYZ" not in names


@pytest.mark.asyncio
async def test_get_search_fulltext_matches_description(
    client: AsyncClient, db_session: AsyncSession
):
    """?q= also matches against the study description field."""
    from datetime import datetime

    study = models.Study(
        name="Proteomics Study Alpha",
        description="Parkinson biomarker discovery cohort",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/search?q=parkinson")
    assert resp.status_code == 200
    names = [s["name"] for s in resp.json()["data"]]
    assert "Proteomics Study Alpha" in names


@pytest.mark.asyncio
async def test_get_search_ontology_filter(client: AsyncClient, db_session: AsyncSession):
    """Extra query params filter on ontology JSONB keys with exact-match semantics."""
    from datetime import datetime

    study_human = models.Study(
        name="Human PBMC Study",
        description="Single-cell RNA-seq",
        ontology={"ncbi_taxon_id": 9606, "tissue": "PBMC"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    study_mouse = models.Study(
        name="Mouse Brain Study",
        description="Mouse bulk RNA-seq",
        ontology={"ncbi_taxon_id": 10090, "tissue": "brain"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([study_human, study_mouse])
    await db_session.commit()

    resp = await client.get("/search?ncbi_taxon_id=9606")
    assert resp.status_code == 200
    names = [s["name"] for s in resp.json()["data"]]
    assert "Human PBMC Study" in names
    assert "Mouse Brain Study" not in names


@pytest.mark.asyncio
async def test_get_search_combined_fts_and_ontology(client: AsyncClient, db_session: AsyncSession):
    """Combined ?q= and ontology filters narrow the result set with AND semantics."""
    from datetime import datetime

    study_a = models.Study(
        name="Diabetes Time Series A",
        description="Longitudinal glucose measurements",
        ontology={"ncbi_taxon_id": 9606, "modality": "time_series"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    study_b = models.Study(
        name="Diabetes Proteomics B",
        description="Diabetes shotgun proteomics",
        ontology={"ncbi_taxon_id": 9606, "modality": "proteomics"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([study_a, study_b])
    await db_session.commit()

    resp = await client.get("/search?q=diabetes&modality=time_series")
    assert resp.status_code == 200
    names = [s["name"] for s in resp.json()["data"]]
    assert "Diabetes Time Series A" in names
    assert "Diabetes Proteomics B" not in names


@pytest.mark.asyncio
async def test_get_search_deleted_studies_excluded(client: AsyncClient, db_session: AsyncSession):
    """Soft-deleted studies are never surfaced by GET /search."""
    from datetime import datetime

    study = models.Study(
        name="Deleted Search Study",
        description="Should never appear",
        is_deleted=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/search?q=deleted")
    assert resp.status_code == 200
    names = [s["name"] for s in resp.json()["data"]]
    assert "Deleted Search Study" not in names


@pytest.mark.asyncio
async def test_get_search_invalid_ontology_key_rejected(client: AsyncClient):
    """Ontology filter keys containing invalid characters return HTTP 400."""
    resp = await client.get("/search?bad-key=value")
    assert resp.status_code == 400
    assert "Invalid ontology filter key" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_get_search_cursor_pagination(client: AsyncClient, db_session: AsyncSession):
    """GET /search honours cursor and limit query parameters."""
    from datetime import datetime

    studies = [
        models.Study(
            name=f"Paginated Search Study {i}",
            created_at=datetime.now(UTC).replace(tzinfo=None),
            updated_at=datetime.now(UTC).replace(tzinfo=None),
        )
        for i in range(5)
    ]
    db_session.add_all(studies)
    await db_session.commit()

    resp1 = await client.get("/search?q=paginated+search+study&limit=3")
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert len(body1["data"]) == 3
    assert body1["next_cursor"] is not None

    resp2 = await client.get(
        f"/search?q=paginated+search+study&limit=3&cursor={body1['next_cursor']}"
    )
    assert resp2.status_code == 200
    body2 = resp2.json()
    # Should get exactly the remaining studies
    remaining = len(studies) - len(body1["data"])
    assert len(body2["data"]) == remaining
    # No ID overlap between pages
    ids1 = {s["id"] for s in body1["data"]}
    ids2 = {s["id"] for s in body2["data"]}
    assert ids1.isdisjoint(ids2)
    # Union of IDs across pages should equal all created studies
    all_ids = ids1 | ids2
    assert len(all_ids) == len(studies)


@pytest.mark.asyncio
async def test_get_search_returns_enriched_fields(client: AsyncClient, db_session: AsyncSession):
    """GET /search always returns enriched response fields alongside data."""
    from datetime import datetime

    study = models.Study(
        name="Enriched Fields Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/search")
    assert resp.status_code == 200
    body = resp.json()
    # Core paginated list
    assert "data" in body
    assert "next_cursor" in body
    # Enriched search response fields
    assert "query" in body
    assert "match_summary" in body
    assert "dataset_matches" in body
    assert "measurement_info" in body
    assert "matrix_info" in body
    assert "modality_distribution" in body
    assert "tissue_distribution" in body
    # match_summary sub-fields
    ms = body["match_summary"]
    assert "total_studies" in ms
    assert "total_dataset_matches" in ms
    assert "total_datasets" in ms


@pytest.mark.asyncio
async def test_get_search_dataset_level_match(client: AsyncClient, db_session: AsyncSession):
    """GET /search?q= finds studies via dataset name match even when study name does not match."""
    from datetime import datetime

    study = models.Study(
        name="Unrelated Study Name XYZ",
        description="No match in study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    dataset = models.Dataset(
        study_id=study.id,
        name="UniqueDatasetAlpha",
        description="A dataset with a unique token",
        modality="rna_seq",
    )
    db_session.add(dataset)
    await db_session.commit()

    resp = await client.get("/search?q=uniquedatasetalpha")
    assert resp.status_code == 200
    body = resp.json()
    # The study should appear via dataset match
    # dataset_matches should include our dataset
    dm = body["dataset_matches"]
    assert any(m["dataset_id"] == dataset.id and m["study_id"] == study.id for m in dm)
    # match_summary reflects dataset-level matches
    assert body["match_summary"]["total_dataset_matches"] >= 1


@pytest.mark.asyncio
async def test_get_search_feature_level_match(client: AsyncClient, db_session: AsyncSession):
    """GET /search?q= finds studies via feature name match."""
    from datetime import datetime

    study = models.Study(
        name="Feature Match Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    dataset = models.Dataset(
        study_id=study.id,
        name="Some Dataset",
        modality="ptm",
    )
    db_session.add(dataset)
    await db_session.commit()

    feature = models.Feature(
        dataset_id=dataset.id,
        name="BRCA2_UNIQUE_TOKEN",
        feature_type="gene",
    )
    db_session.add(feature)
    await db_session.commit()

    resp = await client.get("/search?q=brca2_unique_token")
    assert resp.status_code == 200
    body = resp.json()
    dm = body["dataset_matches"]
    assert any(m["match_type"] == "feature" and m["study_id"] == study.id for m in dm)


@pytest.mark.asyncio
async def test_get_search_modality_distribution_from_datasets(
    client: AsyncClient, db_session: AsyncSession
):
    """modality_distribution is derived from actual datasets of matched studies."""
    from datetime import datetime

    study = models.Study(
        name="Modality Dist Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    for modality in ("rna_seq", "rna_seq", "ptm"):
        db_session.add(models.Dataset(study_id=study.id, name=f"ds_{modality}", modality=modality))
    await db_session.commit()

    resp = await client.get("/search?q=modality+dist+study")
    assert resp.status_code == 200
    body = resp.json()
    md = body["modality_distribution"]
    assert isinstance(md, list)
    modality_names = [e["modality"] for e in md]
    # rna_seq and ptm should appear
    assert "rna_seq" in modality_names
    assert "ptm" in modality_names
    # rna_seq count should be >= ptm since there are 2 vs 1
    rna_count = next(e["count"] for e in md if e["modality"] == "rna_seq")
    pro_count = next(e["count"] for e in md if e["modality"] == "ptm")
    assert rna_count >= pro_count


@pytest.mark.asyncio
async def test_get_search_tissue_distribution(client: AsyncClient, db_session: AsyncSession):
    """tissue_distribution is populated from matched study ontology."""
    from datetime import datetime

    for tissue in ("liver", "liver", "kidney"):
        study = models.Study(
            name=f"Tissue Study {tissue}",
            ontology={"tissue": tissue},
            created_at=datetime.now(UTC).replace(tzinfo=None),
            updated_at=datetime.now(UTC).replace(tzinfo=None),
        )
        db_session.add(study)
    await db_session.commit()

    resp = await client.get("/search?q=tissue+study")
    assert resp.status_code == 200
    body = resp.json()
    td = body["tissue_distribution"]
    assert isinstance(td, list)
    tissue_names = [e["tissue"] for e in td]
    assert "liver" in tissue_names
    assert "kidney" in tissue_names


@pytest.mark.asyncio
async def test_get_search_measurement_info_structure(client: AsyncClient, db_session: AsyncSession):
    """measurement_info contains expected sub-fields."""

    resp = await client.get("/search")
    assert resp.status_code == 200
    body = resp.json()
    mi = body["measurement_info"]
    assert "total_datasets" in mi
    assert "modality_counts" in mi
    assert "measurement_types" in mi
    assert isinstance(mi["measurement_types"], list)


@pytest.mark.asyncio
async def test_get_search_matrix_info_structure(client: AsyncClient, db_session: AsyncSession):
    """matrix_info contains expected sub-fields."""
    resp = await client.get("/search")
    assert resp.status_code == 200
    body = resp.json()
    mxi = body["matrix_info"]
    assert "total_datasets" in mxi
    assert "datasets_with_accessions" in mxi
    assert "accession_sources" in mxi
    assert "modalities_present" in mxi


@pytest.mark.asyncio
async def test_get_search_fields_param_scopes_to_dataset_only(
    client: AsyncClient, db_session: AsyncSession
):
    """GET /search?fields=dataset only searches dataset names, not study names."""
    from datetime import datetime

    # Use a token that appears in the dataset name but NOT in the study name.
    # Query "scopedatasettoken" is a substring of "ScopeDatasetTokenXYZ" (dataset)
    # but is NOT a substring of "ScopeStudyOnlyXYZ" (study).
    study_name_match = models.Study(
        name="ScopeStudyOnlyXYZ",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    study_ds_match = models.Study(
        name="UnrelatedStudyABCD",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([study_name_match, study_ds_match])
    await db_session.commit()

    ds = models.Dataset(
        study_id=study_ds_match.id,
        name="ScopeDatasetTokenXYZ",
        modality="rna_seq",
    )
    db_session.add(ds)
    await db_session.commit()

    # With fields=dataset, only dataset names are searched.
    resp = await client.get("/search?q=scopedatasettoken&fields=dataset")
    assert resp.status_code == 200
    body = resp.json()
    assert "dataset_matches" in body
    assert "modality_distribution" in body
    # Study-name matches should be excluded when fields=dataset
    study_names = [s["name"] for s in body["data"]]
    assert "ScopeStudyOnlyXYZ" not in study_names
    # Dataset-name matches should be included when fields=dataset
    dm_names = [d["dataset_name"] for d in body["dataset_matches"]]
    assert "ScopeDatasetTokenXYZ" in dm_names


@pytest.mark.asyncio
async def test_get_search_fields_param_study_only(client: AsyncClient, db_session: AsyncSession):
    """GET /search?fields=study only searches study names."""
    from datetime import datetime

    study = models.Study(
        name="StudyOnlyFieldToken",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/search?q=studyonlyfieldtoken&fields=study")
    assert resp.status_code == 200
    body = resp.json()
    names = [s["name"] for s in body["data"]]
    assert "StudyOnlyFieldToken" in names


@pytest.mark.asyncio
async def test_get_search_fields_invalid_values_fallback_to_all(client: AsyncClient):
    """?fields= with unrecognized values falls back to searching all fields."""
    resp = await client.get("/search?fields=invalid_field_name")
    assert resp.status_code == 200
    body = resp.json()
    assert "data" in body


@pytest.mark.asyncio
async def test_get_search_fields_samples(client: AsyncClient, db_session: AsyncSession):
    """GET /search?fields=samples finds studies via sample name match."""
    from datetime import datetime

    study = models.Study(
        name="Sample Field Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    dataset = models.Dataset(
        study_id=study.id,
        name="Some Dataset",
        modality="rna_seq",
    )
    db_session.add(dataset)
    await db_session.commit()

    sample = models.Sample(
        dataset_id=dataset.id,
        name="UniqueSampleNameToken",
    )
    db_session.add(sample)
    await db_session.commit()

    resp = await client.get("/search?q=uniquesamplenametoken&fields=samples")
    assert resp.status_code == 200
    body = resp.json()
    dm = body["dataset_matches"]
    assert any(m["match_type"] == "sample" and m["study_id"] == study.id for m in dm)


# ---------------------------------------------------------------------------
# GET /features/trajectory – Global Gene/Feature Search tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_feature_trajectory_no_match(client: AsyncClient):
    """Returns empty results when no feature with the given name exists."""
    resp = await client.get("/features/trajectory?feature_name=NONEXISTENT_GENE_XYZ")
    assert resp.status_code == 200
    body = resp.json()
    assert body["feature_name"] == "NONEXISTENT_GENE_XYZ"
    assert body["total_datasets"] == 0
    assert body["results"] == []


@pytest.mark.asyncio
async def test_feature_trajectory_basic(client: AsyncClient, db_session: AsyncSession):
    """Single feature across two timepoints in one dataset returns correct trajectory."""
    from datetime import datetime

    study = models.Study(
        name="Trajectory Basic Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Trajectory Basic DS",
        modality="rna_seq",
        time_unit="hours",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    tp0 = models.Timepoint(dataset_id=dataset.id, label="T0", description="control")
    tp6 = models.Timepoint(dataset_id=dataset.id, label="T6", description="6 hours")
    db_session.add_all([tp0, tp6])
    await db_session.flush()

    sample0 = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp0.id,
        name="S1_T0",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    sample6 = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp6.id,
        name="S1_T6",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([sample0, sample6])
    await db_session.flush()

    feature = models.Feature(dataset_id=dataset.id, name="TP53", feature_type="gene")
    db_session.add(feature)
    await db_session.flush()

    m0 = models.Measurement(
        sample_id=sample0.id,
        feature_id=feature.id,
        timepoint_id=tp0.id,
        value=100.0,
        measurement_type="rna_tpm",
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    m6 = models.Measurement(
        sample_id=sample6.id,
        feature_id=feature.id,
        timepoint_id=tp6.id,
        value=300.0,
        measurement_type="rna_tpm",
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([m0, m6])
    await db_session.commit()

    resp = await client.get("/features/trajectory?feature_name=TP53")
    assert resp.status_code == 200
    body = resp.json()

    assert body["feature_name"] == "TP53"
    assert body["total_datasets"] >= 1

    # Find the result for our study
    study_result = next(
        (r for r in body["results"] if r["study_name"] == "Trajectory Basic Study"), None
    )
    assert study_result is not None

    ds_result = next(
        (d for d in study_result["datasets"] if d["dataset_name"] == "Trajectory Basic DS"), None
    )
    assert ds_result is not None
    assert ds_result["feature_name"] == "TP53"
    assert ds_result["modality"] == "rna_seq"
    assert ds_result["time_unit"] == "hours"

    traj = ds_result["trajectory"]
    assert len(traj) == 2

    t0_entry = next(t for t in traj if t["timepoint_label"] == "T0")
    t6_entry = next(t for t in traj if t["timepoint_label"] == "T6")

    assert t0_entry["is_control"] is True
    assert t0_entry["mean_value"] == pytest.approx(100.0)
    assert t0_entry["normalized_value"] == pytest.approx(1.0)

    assert t6_entry["is_control"] is False
    assert t6_entry["mean_value"] == pytest.approx(300.0)
    assert t6_entry["normalized_value"] == pytest.approx(3.0)


@pytest.mark.asyncio
async def test_feature_trajectory_case_insensitive(client: AsyncClient, db_session: AsyncSession):
    """Feature name matching is case-insensitive."""
    from datetime import datetime

    study = models.Study(
        name="Case Insensitive Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="CI Dataset",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    tp = models.Timepoint(dataset_id=dataset.id, label="T0")
    db_session.add(tp)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp.id,
        name="CI_S1",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(sample)
    await db_session.flush()

    feature = models.Feature(dataset_id=dataset.id, name="brca1", feature_type="gene")
    db_session.add(feature)
    await db_session.flush()

    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=feature.id,
            value=50.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    # Query with uppercase – should still find the lowercase "brca1" feature.
    resp = await client.get("/features/trajectory?feature_name=BRCA1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_datasets"] >= 1
    study_result = next(
        (r for r in body["results"] if r["study_name"] == "Case Insensitive Study"), None
    )
    assert study_result is not None


@pytest.mark.asyncio
async def test_feature_trajectory_excludes_deleted_study(
    client: AsyncClient, db_session: AsyncSession
):
    """Features in soft-deleted studies are excluded from results."""
    from datetime import datetime

    deleted_study = models.Study(
        name="Deleted Traj Study",
        is_deleted=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(deleted_study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=deleted_study.id,
        name="DS in Deleted Study",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    feature = models.Feature(
        dataset_id=dataset.id, name="DELETED_STUDY_GENE_UNIQUE", feature_type="gene"
    )
    db_session.add(feature)
    await db_session.commit()

    resp = await client.get("/features/trajectory?feature_name=DELETED_STUDY_GENE_UNIQUE")
    assert resp.status_code == 200
    assert resp.json()["total_datasets"] == 0


@pytest.mark.asyncio
async def test_feature_trajectory_excludes_archived_dataset(
    client: AsyncClient, db_session: AsyncSession
):
    """Features in archived datasets are excluded from results."""
    from datetime import datetime

    study = models.Study(
        name="Archived DS Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    archived_ds = models.Dataset(
        study_id=study.id,
        name="Archived Dataset",
        modality="rna_seq",
        is_archived=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(archived_ds)
    await db_session.flush()

    feature = models.Feature(
        dataset_id=archived_ds.id, name="ARCHIVED_DS_GENE_UNIQUE", feature_type="gene"
    )
    db_session.add(feature)
    await db_session.commit()

    resp = await client.get("/features/trajectory?feature_name=ARCHIVED_DS_GENE_UNIQUE")
    assert resp.status_code == 200
    assert resp.json()["total_datasets"] == 0


@pytest.mark.asyncio
async def test_feature_trajectory_normalization_zero_control(
    client: AsyncClient, db_session: AsyncSession
):
    """normalized_value is None when the control timepoint mean is zero."""
    from datetime import datetime

    study = models.Study(
        name="Zero Control Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Zero Control DS",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    tp0 = models.Timepoint(dataset_id=dataset.id, label="T0")
    tp1 = models.Timepoint(dataset_id=dataset.id, label="T1")
    db_session.add_all([tp0, tp1])
    await db_session.flush()

    s0 = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp0.id,
        name="ZC_S0",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    s1 = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp1.id,
        name="ZC_S1",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([s0, s1])
    await db_session.flush()

    feature = models.Feature(
        dataset_id=dataset.id, name="ZERO_CTRL_GENE_UNIQUE", feature_type="gene"
    )
    db_session.add(feature)
    await db_session.flush()

    # Control value is 0; T1 value is non-zero.
    db_session.add(
        models.Measurement(
            sample_id=s0.id,
            feature_id=feature.id,
            value=0.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=s1.id,
            feature_id=feature.id,
            value=200.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    resp = await client.get("/features/trajectory?feature_name=ZERO_CTRL_GENE_UNIQUE")
    assert resp.status_code == 200
    body = resp.json()

    study_result = next(r for r in body["results"] if r["study_name"] == "Zero Control Study")
    traj = study_result["datasets"][0]["trajectory"]
    t0_entry = next(t for t in traj if t["timepoint_label"] == "T0")
    t1_entry = next(t for t in traj if t["timepoint_label"] == "T1")

    assert t0_entry["mean_value"] == pytest.approx(0.0)
    assert t0_entry["normalized_value"] is None  # division by zero avoided
    assert t1_entry["normalized_value"] is None  # no valid control


@pytest.mark.asyncio
async def test_feature_trajectory_multi_sample_mean(client: AsyncClient, db_session: AsyncSession):
    """mean_value is the arithmetic mean over multiple samples at the same timepoint."""
    from datetime import datetime

    study = models.Study(
        name="Multi Sample Mean Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Multi Sample DS",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    tp = models.Timepoint(dataset_id=dataset.id, label="T0")
    db_session.add(tp)
    await db_session.flush()

    s1 = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp.id,
        name="MS_S1",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    s2 = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp.id,
        name="MS_S2",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add_all([s1, s2])
    await db_session.flush()

    feature = models.Feature(
        dataset_id=dataset.id, name="MULTI_SAMPLE_GENE_UNIQUE", feature_type="gene"
    )
    db_session.add(feature)
    await db_session.flush()

    db_session.add(
        models.Measurement(
            sample_id=s1.id,
            feature_id=feature.id,
            value=40.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=s2.id,
            feature_id=feature.id,
            value=60.0,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    resp = await client.get("/features/trajectory?feature_name=MULTI_SAMPLE_GENE_UNIQUE")
    assert resp.status_code == 200
    body = resp.json()

    study_result = next(r for r in body["results"] if r["study_name"] == "Multi Sample Mean Study")
    traj = study_result["datasets"][0]["trajectory"]
    assert len(traj) == 1
    assert traj[0]["mean_value"] == pytest.approx(50.0)
    assert traj[0]["normalized_value"] == pytest.approx(1.0)  # control == itself


@pytest.mark.asyncio
async def test_feature_trajectory_measurement_type_filter(
    client: AsyncClient, db_session: AsyncSession
):
    """measurement_type query param restricts which measurements contribute."""
    from datetime import datetime

    study = models.Study(
        name="MeasType Filter Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="MeasType DS",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    tp = models.Timepoint(dataset_id=dataset.id, label="T0")
    db_session.add(tp)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp.id,
        name="MT_S1",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(sample)
    await db_session.flush()

    feature = models.Feature(
        dataset_id=dataset.id, name="MEASTYPE_GENE_UNIQUE", feature_type="gene"
    )
    db_session.add(feature)
    await db_session.flush()

    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=feature.id,
            value=100.0,
            measurement_type="rna_tpm",
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=feature.id,
            value=9999.0,
            measurement_type="rna_count",
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    resp = await client.get(
        "/features/trajectory?feature_name=MEASTYPE_GENE_UNIQUE&measurement_type=rna_tpm"
    )
    assert resp.status_code == 200
    body = resp.json()

    study_result = next(r for r in body["results"] if r["study_name"] == "MeasType Filter Study")
    traj = study_result["datasets"][0]["trajectory"]
    # Only the rna_tpm measurement should be included.
    assert traj[0]["mean_value"] == pytest.approx(100.0)


@pytest.mark.asyncio
async def test_feature_trajectory_ambiguous_measurement_type_returns_400(
    client: AsyncClient, db_session: AsyncSession
):
    """Returns HTTP 400 when multiple measurement types exist for the same
    (feature_id, sample_id) and no measurement_type filter is specified."""
    from datetime import datetime

    study = models.Study(
        name="Ambiguous MeasType Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Ambiguous DS",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    tp = models.Timepoint(dataset_id=dataset.id, label="T0")
    db_session.add(tp)
    await db_session.flush()

    sample = models.Sample(
        dataset_id=dataset.id,
        timepoint_id=tp.id,
        name="AMB_S1",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(sample)
    await db_session.flush()

    feature = models.Feature(
        dataset_id=dataset.id, name="AMBIGUOUS_MEAS_GENE_UNIQUE", feature_type="gene"
    )
    db_session.add(feature)
    await db_session.flush()

    # Two measurements for the same (feature_id, sample_id) with different types.
    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=feature.id,
            value=100.0,
            measurement_type="rna_tpm",
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    db_session.add(
        models.Measurement(
            sample_id=sample.id,
            feature_id=feature.id,
            value=5000.0,
            measurement_type="rna_count",
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await db_session.commit()

    # Without specifying measurement_type the endpoint must refuse to guess.
    resp = await client.get("/features/trajectory?feature_name=AMBIGUOUS_MEAS_GENE_UNIQUE")
    assert resp.status_code == 400
    assert "measurement_type" in resp.json()["detail"]

    # With measurement_type specified, the endpoint succeeds and uses only those rows.
    resp2 = await client.get(
        "/features/trajectory?feature_name=AMBIGUOUS_MEAS_GENE_UNIQUE&measurement_type=rna_tpm"
    )
    assert resp2.status_code == 200
    body2 = resp2.json()
    study_result = next(
        r for r in body2["results"] if r["study_name"] == "Ambiguous MeasType Study"
    )
    traj = study_result["datasets"][0]["trajectory"]
    assert traj[0]["mean_value"] == pytest.approx(100.0)


# ---------------------------------------------------------------------------
# GET /search/autocomplete tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_autocomplete_missing_q(client: AsyncClient):
    """Omitting the required `q` parameter should return 422."""
    resp = await client.get("/search/autocomplete")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_autocomplete_no_matches(client: AsyncClient):
    """Returns empty lists when nothing matches the query."""
    resp = await client.get("/search/autocomplete?q=xyzzy_no_match_999")
    assert resp.status_code == 200
    body = resp.json()
    assert body["features"] == []
    assert body["ontology_terms"] == []


@pytest.mark.asyncio
async def test_autocomplete_feature_match(client: AsyncClient, db_session: AsyncSession):
    """Feature names matching the partial query are returned."""
    from datetime import datetime

    study = models.Study(
        name="Autocomplete Study",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="AC Dataset",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    db_session.add(models.Feature(dataset_id=dataset.id, name="TP53", feature_type="gene"))
    db_session.add(models.Feature(dataset_id=dataset.id, name="TPXX_OTHER", feature_type="gene"))
    await db_session.commit()

    resp = await client.get("/search/autocomplete?q=tp5")
    assert resp.status_code == 200
    body = resp.json()
    assert "TP53" in body["features"]
    # TPXX_OTHER does not match "tp5"
    assert "TPXX_OTHER" not in body["features"]


@pytest.mark.asyncio
async def test_autocomplete_excludes_deleted_study(client: AsyncClient, db_session: AsyncSession):
    """Features from deleted studies must not appear in autocomplete results."""
    from datetime import datetime

    study = models.Study(
        name="Deleted AC Study",
        is_deleted=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Del AC Dataset",
        modality="rna_seq",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    db_session.add(
        models.Feature(
            dataset_id=dataset.id,
            name="DELETED_STUDY_GENE_UNIQUE",
            feature_type="gene",
        )
    )
    await db_session.commit()

    resp = await client.get("/search/autocomplete?q=DELETED_STUDY_GENE_UNIQUE")
    assert resp.status_code == 200
    body = resp.json()
    assert "DELETED_STUDY_GENE_UNIQUE" not in body["features"]


@pytest.mark.asyncio
async def test_autocomplete_ontology_disease_match(client: AsyncClient, db_session: AsyncSession):
    """Ontology disease values matching the query appear in ontology_terms."""
    from datetime import datetime

    study = models.Study(
        name="Disease Autocomplete Study",
        ontology={"disease": "colorectal cancer", "organism_name": "Homo sapiens"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.commit()

    resp = await client.get("/search/autocomplete?q=colorec")
    assert resp.status_code == 200
    body = resp.json()
    ont_values = [t["value"] for t in body["ontology_terms"]]
    assert "colorectal cancer" in ont_values
    keys = [t["key"] for t in body["ontology_terms"] if t["value"] == "colorectal cancer"]
    assert "disease" in keys


# ---------------------------------------------------------------------------
# GET /datasets/{id}/export
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_export_dataset_not_found(client: AsyncClient):
    """Non-existent dataset returns 404."""
    resp = await client.get("/datasets/999999/export")
    assert resp.status_code == 404


@pytest.mark.asyncio
@pytest.mark.skipif(
    "rnaseq" not in {p.name for p in __import__("packkit").enabled()},
    reason="validates an rna_seq manifest: needs the rnaseq pack",
)
async def test_export_dataset_returns_zip(client: AsyncClient, db_session: AsyncSession):
    """A valid dataset returns a ZIP file with the expected members."""
    import csv
    import io
    import json
    import zipfile
    from datetime import datetime

    study = models.Study(
        name="Export Study",
        description="A study for export testing",
        ontology={"ncbi_taxon_id": 9606, "tissue_bto": "BTO:0000567"},
        accessions={"geo": "GSE99999"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="export_ds",
        description="dataset desc",
        modality="rna_seq",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    feature = models.Feature(dataset_id=dataset.id, name="GENE_A", feature_type="gene")
    sample = models.Sample(dataset_id=dataset.id, name="SAMPLE_1")
    db_session.add(feature)
    db_session.add(sample)
    await db_session.flush()

    measurement = models.Measurement(
        feature_id=feature.id,
        sample_id=sample.id,
        value=3.14,
        is_deleted=False,
    )
    db_session.add(measurement)
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/export")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/zip"
    assert "attachment" in resp.headers["content-disposition"]
    assert f"dataset_{dataset.id}_export.zip" in resp.headers["content-disposition"]

    # Parse the ZIP
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    names = zf.namelist()
    assert "study_manifest.json" in names
    assert "export_ds_matrix.csv" in names

    # Validate manifest
    manifest = json.loads(zf.read("study_manifest.json"))
    assert manifest["study_name"] == "Export Study"
    assert manifest["description"] == "A study for export testing"
    assert manifest["ontology"]["ncbi_taxon_id"] == 9606
    assert manifest["ontology"]["tissue_bto"] == "BTO:0000567"
    assert manifest["accessions"]["geo"] == "GSE99999"
    assert len(manifest["datasets"]) == 1
    ds_entry = manifest["datasets"][0]
    assert ds_entry["name"] == "export_ds"
    assert ds_entry["modality"] == "rna_seq"
    assert ds_entry["matrix_file"] == "export_ds_matrix.csv"
    assert any(fr["filename"] == "export_ds_matrix.csv" for fr in manifest["file_resources"])
    # Verify the manifest satisfies the ingestion schema contract
    import api.manifest_schema as ms

    ms.StudyManifest.model_validate(manifest)

    # Validate CSV content
    csv_text = zf.read("export_ds_matrix.csv").decode()
    reader = list(csv.reader(csv_text.splitlines()))
    # Header row: empty first cell, then sample names
    assert reader[0][0] == ""
    assert reader[0][1] == "SAMPLE_1"
    # Data row: feature name, then value
    assert reader[1][0] == "GENE_A"
    assert float(reader[1][1]) == pytest.approx(3.14)


@pytest.mark.asyncio
async def test_export_dataset_empty_matrix(client: AsyncClient, db_session: AsyncSession):
    """Dataset with no features/samples still returns a valid (header-only) CSV."""
    import csv
    import io
    import json
    import zipfile
    from datetime import datetime

    study = models.Study(
        name="Empty Export Study",
        ontology={"ncbi_taxon_id": 10090},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="empty_ds",
        modality="time_series",
        time_unit="hours",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/export")
    assert resp.status_code == 200

    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    manifest = json.loads(zf.read("study_manifest.json"))
    assert manifest["datasets"][0]["time_unit"] == "hours"

    # CSV should have just the header row with an empty first cell and no columns
    csv_text = zf.read("empty_ds_matrix.csv").decode()
    reader = list(csv.reader(csv_text.splitlines()))
    assert len(reader) == 1
    assert reader[0] == [""]


@pytest.mark.asyncio
async def test_export_dataset_sparse_measurements(client: AsyncClient, db_session: AsyncSession):
    """Missing (feature, sample) pairs produce empty cells in the CSV."""
    import csv
    import io
    import zipfile
    from datetime import datetime

    study = models.Study(
        name="Sparse Export Study",
        ontology={"ncbi_taxon_id": 9606},
        accessions={"geo": "GSE77777"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="sparse_ds",
        modality="rna_seq",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.flush()

    f1 = models.Feature(dataset_id=dataset.id, name="GENE_X", feature_type="gene")
    f2 = models.Feature(dataset_id=dataset.id, name="GENE_Y", feature_type="gene")
    s1 = models.Sample(dataset_id=dataset.id, name="S1")
    s2 = models.Sample(dataset_id=dataset.id, name="S2")
    db_session.add_all([f1, f2, s1, s2])
    await db_session.flush()

    # Only one measurement: GENE_X × S1
    db_session.add(
        models.Measurement(feature_id=f1.id, sample_id=s1.id, value=7.0, is_deleted=False)
    )
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/export")
    assert resp.status_code == 200

    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    csv_text = zf.read("sparse_ds_matrix.csv").decode()
    reader = list(csv.reader(csv_text.splitlines()))

    # Header
    assert reader[0] == ["", "S1", "S2"]
    # GENE_X row: value for S1 present, S2 absent (empty)
    gene_x_row = next(r for r in reader[1:] if r[0] == "GENE_X")
    assert float(gene_x_row[1]) == pytest.approx(7.0)
    assert gene_x_row[2] == ""
    # GENE_Y row: both absent
    gene_y_row = next(r for r in reader[1:] if r[0] == "GENE_Y")
    assert gene_y_row[1] == ""
    assert gene_y_row[2] == ""


@pytest.mark.asyncio
async def test_export_archived_dataset_returns_404(client: AsyncClient, db_session: AsyncSession):
    """Archived (non-latest) dataset versions cannot be exported."""
    from datetime import datetime

    study = models.Study(
        name="Archived Export Study",
        ontology={"ncbi_taxon_id": 9606},
        accessions={"geo": "GSE11111"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    archived_dataset = models.Dataset(
        study_id=study.id,
        name="archived_ds",
        modality="rna_seq",
        version=1,
        version_tag="v1",
        is_archived=True,  # This version has been superseded
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(archived_dataset)
    await db_session.commit()

    resp = await client.get(f"/datasets/{archived_dataset.id}/export")
    assert resp.status_code == 404
    assert "archived" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_export_dataset_missing_ncbi_taxon_returns_422(
    client: AsyncClient, db_session: AsyncSession
):
    """A study whose ontology block is missing ncbi_taxon_id returns 422."""
    from datetime import datetime

    study = models.Study(
        name="No Taxon Study",
        ontology={},  # ncbi_taxon_id missing
        accessions={"geo": "GSE22222"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="no_taxon_ds",
        modality="rna_seq",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/export")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_export_dataset_rna_seq_without_accessions_returns_422(
    client: AsyncClient, db_session: AsyncSession
):
    """An rna_seq dataset whose parent study has no GEO/SRA accession returns 422."""
    from datetime import datetime

    study = models.Study(
        name="No Accessions Study",
        ontology={"ncbi_taxon_id": 9606},
        accessions=None,  # rna_seq requires GEO or SRA
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(study)
    await db_session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="no_acc_ds",
        modality="rna_seq",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(dataset)
    await db_session.commit()

    resp = await client.get(f"/datasets/{dataset.id}/export")
    assert resp.status_code == 422
