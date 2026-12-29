"""User management (admin; AUTH_MODE=jwt)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import asc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

import audit
import auth
import models
from config import get_settings
from database import get_session
from deps import Principal, require_admin

router = APIRouter(tags=["users"])

Role = auth.ROLES  # for the docs


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=150, pattern=r"^[A-Za-z0-9_.@-]+$")
    password: str = Field(min_length=auth.MIN_PASSWORD_LENGTH)
    role: str = Field(pattern="^(viewer|curator|admin)$")


class UserUpdate(BaseModel):
    role: str | None = Field(None, pattern="^(viewer|curator|admin)$")
    is_active: bool | None = None
    password: str | None = Field(None, min_length=auth.MIN_PASSWORD_LENGTH)


def _jwt_mode_only() -> None:
    if get_settings().auth_mode != "jwt":
        raise HTTPException(status_code=409, detail="Users are managed in AUTH_MODE=jwt only.")


@router.get("/admin/users", response_model=dict[str, Any])
async def list_users(
    _: Principal = Depends(require_admin), session: AsyncSession = Depends(get_session)
):
    _jwt_mode_only()
    users = (await session.execute(select(models.User).order_by(asc(models.User.id)))).scalars()
    return {"data": [UserOut.model_validate(u).model_dump() for u in users]}


@router.post("/admin/users", status_code=201, response_model=dict[str, Any])
async def create_user(
    body: UserCreate,
    admin: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    _jwt_mode_only()
    try:
        user = await auth.create_user(session, body.username, body.password, body.role)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="That username is taken.") from None
    await audit.record(
        session,
        table_name="users",
        record_id=user.id,
        operation="INSERT",
        user_id=admin.username,
        new_data=_safe(user),
    )
    await session.commit()
    return UserOut.model_validate(user).model_dump()


@router.patch("/admin/users/{user_id}", response_model=dict[str, Any])
async def update_user(
    user_id: int,
    body: UserUpdate,
    admin: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    _jwt_mode_only()
    user = await session.get(models.User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    before = _safe(user)
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password is not None:
        user.password_hash = auth.hash_password(body.password)
    await audit.record(
        session,
        table_name="users",
        record_id=user.id,
        operation="UPDATE",
        user_id=admin.username,
        old_data=before,
        new_data=_safe(user),
    )
    await session.commit()
    return UserOut.model_validate(user).model_dump()


def _safe(user: models.User) -> dict[str, Any]:
    """The user's row for the audit log, without the password hash."""
    row = audit.snapshot(user)
    row.pop("password_hash", None)
    return row
