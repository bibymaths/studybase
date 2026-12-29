"""Login and the current user."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

import auth
from config import get_settings
from database import get_session

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/auth/login", response_model=dict[str, Any])
async def login(body: LoginRequest, session: AsyncSession = Depends(get_session)):
    """Exchange a username and password for a bearer token (jwt and single-user modes)."""
    settings = get_settings()
    if settings.auth_mode == "none":
        raise HTTPException(status_code=409, detail="AUTH_MODE=none: there is no login.")
    principal = await auth.authenticate(session, body.username, body.password, settings)
    if principal is None:
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    token, lifetime = auth.issue_token(principal.username, settings)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": lifetime,
        "user": {"username": principal.username, "role": principal.role},
    }


@router.get("/auth/me", response_model=dict[str, Any])
async def me(user: auth.Principal = Depends(auth.current_user)):
    """The logged-in user and their role."""
    return {"username": user.username, "role": user.role, "auth_mode": get_settings().auth_mode}


@router.get("/auth/config", response_model=dict[str, Any])
async def auth_config():
    """How this server authenticates (for the web app's login page)."""
    return {"auth_mode": get_settings().auth_mode, "roles": list(auth.ROLES)}
