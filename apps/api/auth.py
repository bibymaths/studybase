"""
Authentication and roles.

* Passwords: scrypt from the standard library (``hash_password``).
* Tokens: JSON Web Tokens signed with JWT_SECRET (HS256), holding the
  username; the role is read from the database on every request, so a role
  change or a deactivation takes effect at once.
* AUTH_MODE (config.Settings): jwt, single-user or none.
* ADMIN_API_KEY: a service token with the admin role in every mode.

Responses: no token 401; an expired token 401; an unknown or invalid token
403; too low a role 403.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import models
from config import Settings, get_settings
from database import get_session

logger = logging.getLogger(__name__)

ROLES = ("viewer", "curator", "admin")
_RANK = {role: i for i, role in enumerate(ROLES)}
#: The user recorded in the audit log for requests made with ADMIN_API_KEY.
SERVICE_USER = "admin"
MIN_PASSWORD_LENGTH = 12

# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    b64 = base64.b64encode
    return "scrypt${n}${r}${p}${salt}${hash}".format(
        **_SCRYPT, salt=b64(salt).decode(), hash=b64(digest).decode()
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    candidate = hashlib.scrypt(
        password.encode(), salt=base64.b64decode(salt), dklen=32, n=int(n), r=int(r), p=int(p)
    )
    return hmac.compare_digest(candidate, base64.b64decode(digest))


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------


@cache
def _process_secret() -> str:
    logger.warning("JWT_SECRET is not set: using a random secret; logins end on restart.")
    return secrets.token_urlsafe(48)


def _secret(settings: Settings) -> str:
    return settings.jwt_secret or _process_secret()


def issue_token(username: str, settings: Settings) -> tuple[str, int]:
    """A signed token for ``username`` and its lifetime in seconds."""
    lifetime = settings.jwt_expire_minutes * 60
    now = datetime.now(UTC)
    claims = {"sub": username, "iat": now, "exp": now + timedelta(seconds=lifetime)}
    return jwt.encode(claims, _secret(settings), algorithm="HS256"), lifetime


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


async def create_user(
    session: AsyncSession, username: str, password: str, role: str
) -> models.User:
    if role not in _RANK:
        raise ValueError(f"role must be one of {', '.join(ROLES)}")
    user = models.User(
        username=username,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    session.add(user)
    await session.flush()
    return user


async def ensure_admin(session: AsyncSession, settings: Settings) -> bool:
    """jwt mode: create ADMIN_USERNAME as an admin unless that user exists."""
    if settings.auth_mode != "jwt" or not settings.admin_username or not settings.admin_password:
        return False
    found = await session.execute(
        select(models.User.id).where(models.User.username == settings.admin_username)
    )
    if found.scalar_one_or_none() is not None:
        return False
    await create_user(session, settings.admin_username, settings.admin_password, "admin")
    await session.commit()
    logger.info("Created the first admin user %r.", settings.admin_username)
    return True


async def authenticate(
    session: AsyncSession, username: str, password: str, settings: Settings
) -> Principal | None:
    """The principal for a correct username and password, else None."""
    if settings.auth_mode == "single-user":
        ok = (
            settings.admin_username is not None
            and settings.admin_password is not None
            and hmac.compare_digest(username, settings.admin_username)
            and hmac.compare_digest(password, settings.admin_password)
        )
        return Principal(username, "admin") if ok else None
    if settings.auth_mode != "jwt":
        return None
    user = (
        await session.execute(select(models.User).where(models.User.username == username))
    ).scalar_one_or_none()
    if user is None:
        # Spend the same time as a real check, so unknown names are not revealed.
        verify_password(password, hash_password("not-a-real-password"))
        return None
    if not user.is_active or not verify_password(password, user.password_hash):
        return None
    return Principal(user.username, user.role)


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Principal:
    username: str
    role: str

    def has(self, role: str) -> bool:
        return _RANK[self.role] >= _RANK[role]


_bearer = HTTPBearer(auto_error=False)


def _is_local(request: Request) -> bool:
    host = request.client.host if request.client else ""
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host in {"localhost", "testclient"}


async def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> Principal:
    """The authenticated caller; 401 without a token, 403 with a bad one."""
    settings = get_settings()
    token = credentials.credentials if credentials else None
    if token and settings.admin_api_key and hmac.compare_digest(token, settings.admin_api_key):
        return Principal(SERVICE_USER, "admin")
    if settings.auth_mode == "none":
        if _is_local(request):
            return Principal("local", "admin")
        raise HTTPException(status_code=403, detail="AUTH_MODE=none accepts local requests only.")
    if token is None:
        raise HTTPException(
            status_code=401, detail="Not logged in.", headers={"WWW-Authenticate": "Bearer"}
        )
    try:
        claims = jwt.decode(token, _secret(settings), algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401,
            detail="The login has expired; log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=403, detail="Invalid token.") from None
    username = claims.get("sub")
    if settings.auth_mode == "single-user":
        if username != settings.admin_username:
            raise HTTPException(status_code=403, detail="Invalid token.")
        return Principal(username, "admin")
    user = (
        await session.execute(select(models.User).where(models.User.username == username))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=403, detail="This user no longer has access.")
    return Principal(user.username, user.role)


def require_role(role: str):
    """A dependency: the caller, who must have at least ``role``."""
    if role not in _RANK:
        raise ValueError(role)

    async def check(user: Principal = Depends(current_user)) -> Principal:
        if not user.has(role):
            raise HTTPException(status_code=403, detail=f"This needs the {role} role.")
        return user

    check.__name__ = f"require_{role}"
    return check


require_viewer = require_role("viewer")
require_curator = require_role("curator")
require_admin = require_role("admin")
