"""Time-series manifest rule: a time_series dataset declares its time unit."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

import manifest_schema
import packkit

pytestmark = pytest.mark.skipif(
    "timeseries" not in {p.name for p in packkit.enabled()}, reason="timeseries pack is off"
)


def _dataset(**kw) -> dict:
    return {"name": "d", "modality": "time_series", "matrix_file": "m.csv", **kw}


def test_time_unit_is_required():
    with pytest.raises(ValidationError, match="time_unit is required"):
        manifest_schema.DatasetManifest.model_validate(_dataset())
    assert manifest_schema.DatasetManifest.model_validate(_dataset(time_unit="hours"))
