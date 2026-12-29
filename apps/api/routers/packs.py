"""Data-type packs switched on in this deployment."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

import packkit

router = APIRouter()


@router.get("/packs", response_model=dict[str, Any])
async def list_packs() -> dict[str, Any]:
    """The enabled packs: their modalities, feature types, tables and web views."""
    return {"data": [pack.describe() for pack in packkit.enabled()]}
