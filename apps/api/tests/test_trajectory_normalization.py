"""
Trajectory normalization is explicit (#41).

GET /features/trajectory takes ``baseline`` (first_timepoint, none, or the
label of a timepoint) and ``scale`` (linear: divide by the baseline mean;
log: subtract it).  Packs set the scale for their measurement types; each
dataset in the response says what was applied, and a missing or unusable
baseline gives null values with a reason, never a made-up number.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

import models

T0 = datetime(2026, 1, 1, tzinfo=UTC).replace(tzinfo=None)


async def make_series(db, feature: str, values_by_tp, measurement_type=None, labels=None):
    """One dataset: a timepoint per entry of values_by_tp, one sample per value."""
    study = models.Study(name=f"Traj {feature}")
    db.add(study)
    await db.flush()
    ds = models.Dataset(study_id=study.id, name=f"ds {feature}", modality="generic")
    db.add(ds)
    await db.flush()
    feat = models.Feature(dataset_id=ds.id, name=feature, feature_type="custom", meta={})
    db.add(feat)
    await db.flush()
    for i, values in enumerate(values_by_tp):
        label = labels[i] if labels else f"T{i}"
        tp = models.Timepoint(dataset_id=ds.id, label=label, time_value=T0 + timedelta(hours=i))
        db.add(tp)
        await db.flush()
        for j, v in enumerate(values):
            s = models.Sample(dataset_id=ds.id, name=f"{label}-{j}", timepoint_id=tp.id, meta={})
            db.add(s)
            await db.flush()
            if v is not None:
                db.add(
                    models.Measurement(
                        sample_id=s.id,
                        feature_id=feat.id,
                        value=v,
                        measurement_type=measurement_type,
                    )
                )
    await db.commit()


async def trajectory(client, feature, **params):
    resp = await client.get("/features/trajectory", params={"feature_name": feature, **params})
    assert resp.status_code == 200, resp.text
    ds = resp.json()["results"][0]["datasets"][0]
    return ds["normalization"], [t["normalized_value"] for t in ds["trajectory"]], ds


async def test_default_is_ratio_to_first_timepoint(client, db_session):
    await make_series(db_session, "TrajDefault", [[2.0], [4.0], [1.0]])
    norm, values, _ = await trajectory(client, "TrajDefault")
    assert values == [1.0, 2.0, 0.5]
    assert norm["baseline"] == "first_timepoint"
    assert norm["scale"] == "linear"
    assert norm["source"] == "default"
    assert norm["reason"] is None


async def test_log_scale_subtracts(client, db_session):
    await make_series(db_session, "TrajLog", [[2.0], [3.0], [1.5]])
    norm, values, _ = await trajectory(client, "TrajLog", scale="log")
    assert values == [0.0, 1.0, -0.5]
    assert (norm["scale"], norm["source"]) == ("log", "query")


async def test_named_baseline(client, db_session):
    await make_series(db_session, "TrajNamed", [[2.0], [4.0], [8.0]], labels=["0h", "ctrl", "6h"])
    norm, values, ds = await trajectory(client, "TrajNamed", baseline="ctrl")
    assert values == [0.5, 1.0, 2.0]
    assert [t["is_control"] for t in ds["trajectory"]] == [False, True, False]
    assert norm["baseline"] == "ctrl"
    assert norm["baseline_timepoint_id"] == ds["trajectory"][1]["timepoint_id"]


async def test_no_baseline(client, db_session):
    await make_series(db_session, "TrajNone", [[2.0], [4.0]])
    norm, values, ds = await trajectory(client, "TrajNone", baseline="none")
    assert values == [None, None]
    assert [t["mean_value"] for t in ds["trajectory"]] == [2.0, 4.0]
    assert "none" in norm["reason"]


async def test_unknown_named_baseline_gives_null_and_reason(client, db_session):
    await make_series(db_session, "TrajMissing", [[2.0], [4.0]])
    norm, values, _ = await trajectory(client, "TrajMissing", baseline="nope")
    assert values == [None, None]
    assert "nope" in norm["reason"]


async def test_zero_baseline_on_linear_scale_is_null_not_zero(client, db_session):
    await make_series(db_session, "TrajZero", [[0.0], [4.0]])
    norm, values, _ = await trajectory(client, "TrajZero")
    assert values == [None, None]
    assert "zero" in norm["reason"]


async def test_zero_baseline_on_log_scale_is_fine(client, db_session):
    await make_series(db_session, "TrajZeroLog", [[0.0], [1.5]])
    norm, values, _ = await trajectory(client, "TrajZeroLog", scale="log")
    assert values == [0.0, 1.5]
    assert norm["reason"] is None


async def test_baseline_without_values_is_null_with_reason(client, db_session):
    await make_series(db_session, "TrajEmpty", [[None], [4.0]])
    norm, values, _ = await trajectory(client, "TrajEmpty")
    assert values == [None, None]
    assert "no values" in norm["reason"]


@pytest.mark.parametrize("params", [{"scale": "sqrt"}, {"baseline": ""}])
async def test_invalid_settings_are_rejected(client, params):
    resp = await client.get("/features/trajectory", params={"feature_name": "x", **params})
    assert resp.status_code == 422
