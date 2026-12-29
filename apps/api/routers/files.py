"""File download."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import models
from database import get_session

router = APIRouter()


@router.get("/files/{file_id}")
async def get_file(
    file_id: int,
    session: AsyncSession = Depends(get_session),
):
    stmt = select(models.File).where(models.File.id == file_id)
    result = await session.execute(stmt)
    file_record = result.scalar_one_or_none()

    if not file_record:
        raise HTTPException(status_code=404, detail="File not found")

    file_path = Path(file_record.path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")

    return FileResponse(
        path=str(file_path),
        media_type=file_record.file_type or "application/octet-stream",
        filename=file_path.name,
        headers={"Content-Disposition": f'attachment; filename="{file_path.name}"'},
    )
