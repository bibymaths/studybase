"""The study manifest as JSON Schema, for the packs switched on."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

import manifest_schema

router = APIRouter()


@router.get("/manifest/schema", response_model=dict[str, Any])
async def get_manifest_schema() -> dict[str, Any]:
    """JSON Schema of study_manifest.json, for checking a manifest before upload."""
    return manifest_schema.json_schema()
