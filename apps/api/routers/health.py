"""Health check."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter

router = APIRouter()


@router.get("/health", tags=["health"])
async def health() -> dict[str, Any]:
    """Simple health check."""
    return {"status": "ok", "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat()}
