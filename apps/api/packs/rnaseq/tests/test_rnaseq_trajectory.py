"""RNA-seq value types set the trajectory scale: TPM/counts linear, log2 values log."""

from __future__ import annotations

import pytest

import packkit
from tests.test_trajectory_normalization import make_series, trajectory

pytestmark = pytest.mark.skipif(
    "rnaseq" not in {p.name for p in packkit.enabled()}, reason="rnaseq pack is off"
)


async def test_log2_fold_change_defaults_to_log(client, db_session):
    await make_series(
        db_session, "RnaTrajLfc", [[1.0], [2.5]], measurement_type="rna_log2_fold_change"
    )
    norm, values, _ = await trajectory(
        client, "RnaTrajLfc", measurement_type="rna_log2_fold_change"
    )
    assert (norm["scale"], norm["source"]) == ("log", "pack")
    assert values == [0.0, 1.5]


async def test_tpm_defaults_to_linear(client, db_session):
    await make_series(db_session, "RnaTrajTpm", [[2.0], [6.0]], measurement_type="rna_tpm")
    norm, values, _ = await trajectory(client, "RnaTrajTpm", measurement_type="rna_tpm")
    assert (norm["scale"], norm["source"]) == ("linear", "pack")
    assert values == [1.0, 3.0]


async def test_query_overrides_the_pack(client, db_session):
    await make_series(
        db_session, "RnaTrajOverride", [[1.0], [2.0]], measurement_type="rna_log2_fold_change"
    )
    norm, values, _ = await trajectory(
        client, "RnaTrajOverride", measurement_type="rna_log2_fold_change", scale="linear"
    )
    assert (norm["scale"], norm["source"]) == ("linear", "query")
    assert values == [1.0, 2.0]
