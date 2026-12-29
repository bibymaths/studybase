"""
Application-level audit log.

Every write made through the HTTP API records one ``audit_logs`` row per
changed record, with the acting user, on every database backend.

On PostgreSQL databases created from ``packages/db/schema.sql`` a trigger
also writes audit rows.  To avoid recording the same change twice, the API
sets the transaction-local setting ``app.audit_by_app = 'on'`` and the
trigger skips rows while it is set.  Writes made outside the API (ingest
scripts, psql) are still recorded by the trigger.
"""
from __future__ import annotations

import datetime as _dt
import decimal
import uuid
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

import models


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (_dt.datetime, _dt.date, _dt.time)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return str(value)


def snapshot(obj: Any) -> dict[str, Any]:
    """Return the column values of an ORM object, keyed by column name.

    Values are kept as they are (``None`` stays ``None``); only types JSON
    cannot hold are turned into strings.
    """
    mapper = inspect(obj).mapper
    out: dict[str, Any] = {}
    for attr in mapper.column_attrs:
        column = attr.columns[0]
        out[column.name] = _json_safe(getattr(obj, attr.key))
    return out


async def record(
    session: AsyncSession,
    *,
    table_name: str,
    record_id: int,
    operation: str,
    user_id: str | None,
    old_data: dict[str, Any] | None = None,
    new_data: dict[str, Any] | None = None,
) -> None:
    """Add an audit row to the session; it is committed with the change."""
    if session.get_bind().dialect.name == "postgresql":
        await session.execute(text("SELECT set_config('app.audit_by_app', 'on', true)"))
    session.add(
        models.AuditLog(
            table_name=table_name,
            record_id=record_id,
            operation=operation,
            old_data=old_data,
            new_data=new_data,
            changed_at=_dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None),
            user_id=user_id,
        )
    )
