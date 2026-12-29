"""File download, from the configured storage."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import models
import storage
from database import get_session

router = APIRouter()


def _chunks(fh, size: int = 1 << 16) -> Iterator[bytes]:
    try:
        while chunk := fh.read(size):
            yield chunk
    finally:
        fh.close()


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

    media_type = file_record.file_type or "application/octet-stream"
    name = PurePosixPath(file_record.path).name
    disposition = {"Content-Disposition": f'attachment; filename="{name}"'}

    # Rows from before #47 hold an absolute path on local disk: serve it as before.
    if Path(file_record.path).is_absolute():
        legacy = Path(file_record.path)
        if not legacy.is_file():
            raise HTTPException(status_code=404, detail="File not found in storage")
        return FileResponse(path=str(legacy), media_type=media_type, headers=disposition)

    try:
        fh = storage.get_storage().open(file_record.path)
    except (FileNotFoundError, ValueError):
        raise HTTPException(status_code=404, detail="File not found in storage") from None
    return StreamingResponse(_chunks(fh), media_type=media_type, headers=disposition)
