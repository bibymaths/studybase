"""Time-series pack: no tables of its own; the core timepoints and trajectories."""

from __future__ import annotations

import pytest

import packkit
from packs.timeseries import PACK

pytestmark = pytest.mark.skipif(
    "timeseries" not in {p.name for p in packkit.enabled()}, reason="timeseries pack is off"
)


def test_declares_its_modality():
    assert PACK.modalities["time_series"].feature_type == "custom"
    assert PACK.tables() == []
    assert PACK.migrations is None


def test_offers_the_trajectory_view():
    assert PACK.web_view == "trajectory"


async def test_listed_by_the_packs_endpoint(client):
    resp = await client.get("/packs")
    names = [p["name"] for p in resp.json()["data"]]
    assert "timeseries" in names
