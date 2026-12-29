"""
Authentication and roles (#46).

AUTH_MODE: jwt (default: users and passwords, login issues a JWT),
single-user (one admin from .env) or none (local requests only).
Roles: viewer < curator < admin.  ADMIN_API_KEY stays a service token with
the admin role in every mode.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

import jwt as pyjwt
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

import auth
import config
import models
from database import get_session
from main import app

SECRET = "s" * 40


@pytest.fixture
def auth_env(monkeypatch):
    """jwt mode with a known secret; returns a function to set more settings."""

    def apply(**values):
        for key, value in values.items():
            if value is None:
                monkeypatch.delenv(key.upper(), raising=False)
            else:
                monkeypatch.setenv(key.upper(), str(value))
        config.get_settings.cache_clear()

    apply(auth_mode="jwt", jwt_secret=SECRET, admin_api_key=None)
    yield apply
    config.get_settings.cache_clear()


_n = 0


@pytest_asyncio.fixture
async def make_user(db_session):
    async def make(role: str, password: str = "correct horse battery", active: bool = True):
        global _n
        _n += 1
        user = await auth.create_user(db_session, f"{role}{_n}", password, role)
        user.is_active = active
        await db_session.commit()
        return user

    return make


async def _login(client, username, password):
    return await client.post("/auth/login", json={"username": username, "password": password})


async def _token(client, user, password="correct horse battery") -> dict:
    resp = await _login(client, user.username, password)
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _records(db) -> dict[str, int]:
    study = models.Study(name="Auth study")
    db.add(study)
    await db.flush()
    ds = models.Dataset(study_id=study.id, name="d", modality="generic")
    db.add(ds)
    await db.flush()
    s = models.Sample(dataset_id=ds.id, name="s", meta={})
    f = models.Feature(dataset_id=ds.id, name="f", feature_type="custom", meta={})
    db.add_all([s, f])
    await db.flush()
    m = models.Measurement(sample_id=s.id, feature_id=f.id, value=1.0)
    db.add(m)
    await db.commit()
    return {"study": study.id, "dataset": ds.id, "measurement": m.id}


# ---------------------------------------------------------------------------
# Passwords and tokens
# ---------------------------------------------------------------------------


def test_password_hashes_are_salted_and_verifiable():
    a, b = auth.hash_password("pw-123456789"), auth.hash_password("pw-123456789")
    assert a != b
    assert auth.verify_password("pw-123456789", a)
    assert not auth.verify_password("wrong", a)
    assert "pw-123456789" not in a


async def test_login_and_me(client, auth_env, make_user):
    user = await make_user("curator")
    headers = await _token(client, user)
    me = await client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json() == {"username": user.username, "role": "curator", "auth_mode": "jwt"}


@pytest.mark.parametrize("case", ["wrong_password", "unknown_user", "inactive"])
async def test_login_refusals_are_401(client, auth_env, make_user, case):
    user = await make_user("viewer", active=case != "inactive")
    name = "nobody" if case == "unknown_user" else user.username
    password = "nope" if case == "wrong_password" else "correct horse battery"
    resp = await _login(client, name, password)
    assert resp.status_code == 401


async def test_expired_token_is_401(client, auth_env, make_user):
    user = await make_user("admin")
    token = pyjwt.encode(
        {"sub": user.username, "role": "admin", "exp": int(time.time()) - 10},
        SECRET,
        algorithm="HS256",
    )
    resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"]


async def test_forged_token_is_403(client, auth_env, make_user):
    user = await make_user("viewer")
    forged = pyjwt.encode(
        {"sub": user.username, "role": "admin", "exp": int(time.time()) + 60},
        "another-secret-" * 3,
        algorithm="HS256",
    )
    resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert resp.status_code == 403


async def test_role_comes_from_the_database_not_the_token(client, auth_env, make_user, db_session):
    user = await make_user("admin")
    headers = await _token(client, user)
    user.role = "viewer"
    await db_session.commit()
    assert (await client.get("/auth/me", headers=headers)).json()["role"] == "viewer"
    user.is_active = False
    await db_session.commit()
    assert (await client.get("/auth/me", headers=headers)).status_code == 403


# ---------------------------------------------------------------------------
# Each role on each write endpoint
# ---------------------------------------------------------------------------

ENDPOINTS = [
    # (method, path, body, lowest role allowed)
    ("DELETE", "/studies/{study}", None, "admin"),
    ("DELETE", "/datasets/{dataset}", None, "admin"),
    ("DELETE", "/measurements/{measurement}", None, "admin"),
    ("POST", "/datasets/{dataset}/new-version", None, "curator"),
    ("PATCH", "/admin/studies/{study}/ontology", {"ontology": {"ncbi_taxon_id": 9606}}, "curator"),
    ("GET", "/admin/curation", None, "curator"),
    ("GET", "/audit-logs", None, "curator"),
    ("GET", "/admin/users", None, "admin"),
]
RANK = {"viewer": 0, "curator": 1, "admin": 2}


@pytest.mark.parametrize("role", ["anonymous", "viewer", "curator", "admin"])
@pytest.mark.parametrize(
    ("method", "path", "body", "needs"), ENDPOINTS, ids=[e[1] for e in ENDPOINTS]
)
async def test_role_matrix(
    client, auth_env, make_user, db_session, role, method, path, body, needs
):
    ids = await _records(db_session)
    headers = {}
    if role != "anonymous":
        headers = await _token(client, await make_user(role))
    resp = await client.request(method, path.format(**ids), json=body, headers=headers)
    if role == "anonymous":
        assert resp.status_code == 401
    elif RANK[role] < RANK[needs]:
        assert resp.status_code == 403, resp.text
    else:
        assert resp.status_code == 200, resp.text


async def test_writes_record_the_user(client, auth_env, make_user, db_session):
    ids = await _records(db_session)
    user = await make_user("curator")
    headers = await _token(client, user)
    resp = await client.patch(
        f"/admin/studies/{ids['study']}/ontology",
        json={"ontology": {"ncbi_taxon_id": 10090}},
        headers=headers,
    )
    assert resp.status_code == 200
    row = (
        (
            await db_session.execute(
                select(models.AuditLog)
                .where(
                    models.AuditLog.table_name == "studies",
                    models.AuditLog.record_id == ids["study"],
                )
                .order_by(models.AuditLog.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert row.user_id == user.username


async def test_reads_stay_public(client, auth_env):
    assert (await client.get("/studies")).status_code == 200
    assert (await client.get("/search")).status_code == 200


async def test_admin_api_key_is_still_an_admin_token(client, auth_env, db_session):
    auth_env(admin_api_key="k" * 32)
    ids = await _records(db_session)
    resp = await client.delete(
        f"/studies/{ids['study']}", headers={"Authorization": "Bearer " + "k" * 32}
    )
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# User management (admin, jwt mode)
# ---------------------------------------------------------------------------


async def test_admin_manages_users(client, auth_env, make_user):
    headers = await _token(client, await make_user("admin"))
    created = await client.post(
        "/admin/users",
        json={"username": "newcurator", "password": "a long password 1", "role": "curator"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert "password" not in created.text and "hash" not in created.text
    uid = created.json()["id"]
    dup = await client.post(
        "/admin/users",
        json={"username": "newcurator", "password": "a long password 1", "role": "viewer"},
        headers=headers,
    )
    assert dup.status_code == 409
    changed = await client.patch(f"/admin/users/{uid}", json={"role": "admin"}, headers=headers)
    assert changed.json()["role"] == "admin"
    off = await client.patch(f"/admin/users/{uid}", json={"is_active": False}, headers=headers)
    assert off.json()["is_active"] is False
    assert (await _login(client, "newcurator", "a long password 1")).status_code == 401
    names = [
        u["username"] for u in (await client.get("/admin/users", headers=headers)).json()["data"]
    ]
    assert "newcurator" in names


async def test_short_passwords_are_refused(client, auth_env, make_user):
    headers = await _token(client, await make_user("admin"))
    resp = await client.post(
        "/admin/users",
        json={"username": "x1", "password": "short", "role": "viewer"},
        headers=headers,
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# single-user and none modes
# ---------------------------------------------------------------------------


async def test_single_user_mode(client, auth_env):
    auth_env(auth_mode="single-user", admin_username="boss", admin_password="a very long pw")
    assert (await _login(client, "boss", "wrong")).status_code == 401
    resp = await _login(client, "boss", "a very long pw")
    assert resp.status_code == 200
    me = await client.get(
        "/auth/me", headers={"Authorization": f"Bearer {resp.json()['access_token']}"}
    )
    assert me.json() == {"username": "boss", "role": "admin", "auth_mode": "single-user"}


async def test_single_user_mode_has_no_user_management(client, auth_env):
    auth_env(auth_mode="single-user", admin_username="boss", admin_password="a very long pw")
    resp = await _login(client, "boss", "a very long pw")
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    assert (await client.get("/admin/users", headers=headers)).status_code == 409


async def _client_from(db_session, host: str) -> AsyncClient:
    async def override():
        yield db_session

    app.dependency_overrides[get_session] = override
    return AsyncClient(transport=ASGITransport(app=app, client=(host, 1234)), base_url="http://t")


@pytest.mark.parametrize(("host", "status"), [("127.0.0.1", 200), ("203.0.113.9", 403)])
async def test_none_mode_trusts_local_requests_only(auth_env, db_session, host, status):
    auth_env(auth_mode="none")
    try:
        async with await _client_from(db_session, host) as c:
            resp = await c.get("/admin/curation")
        assert resp.status_code == status
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Production checks and bootstrap
# ---------------------------------------------------------------------------


def _settings(**values):
    return config.Settings(_env_file=None, **values)


def test_production_jwt_needs_a_secret():
    problems = _settings(environment="production", auth_mode="jwt").production_problems()
    assert any("JWT_SECRET" in p for p in problems)
    ok = _settings(environment="production", auth_mode="jwt", jwt_secret=SECRET)
    assert ok.production_problems() == []


def test_production_refuses_auth_mode_none():
    problems = _settings(environment="production", auth_mode="none").production_problems()
    assert any("AUTH_MODE" in p for p in problems)


def test_production_single_user_needs_credentials():
    problems = _settings(
        environment="production", auth_mode="single-user", jwt_secret=SECRET
    ).production_problems()
    assert any("ADMIN_PASSWORD" in p for p in problems)


def test_default_mode_is_jwt():
    assert _settings().auth_mode == "jwt"


async def test_bootstrap_creates_the_first_admin_once(db_session, auth_env):
    auth_env(admin_username="firstadmin", admin_password="first admin password")
    settings = config.get_settings()
    assert await auth.ensure_admin(db_session, settings) is True
    assert await auth.ensure_admin(db_session, settings) is False
    user = (
        await db_session.execute(select(models.User).where(models.User.username == "firstadmin"))
    ).scalar_one()
    assert user.role == "admin"
    # PostgreSQL returns TIMESTAMPTZ values with a timezone, SQLite without one.
    created = user.created_at.replace(tzinfo=None)
    assert created <= datetime.now(UTC).replace(tzinfo=None)


def test_create_user_script(tmp_path):
    import sqlite3
    import subprocess
    import sys
    from pathlib import Path

    api_dir = Path(__file__).resolve().parents[1]
    db = tmp_path / "users.db"
    env = {"PATH": "/usr/bin:/bin", "ENV_FILE": "", "DATABASE_URL": f"sqlite+aiosqlite:///{db}"}
    run = lambda *a, pw="a long enough password": subprocess.run(  # noqa: E731
        [sys.executable, str(api_dir / "scripts" / "create_user.py"), *a, "--password-stdin"],
        input=pw + "\n",
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    ok = run("--username", "ada", "--role", "admin")
    assert ok.returncode == 0, ok.stderr
    row = sqlite3.connect(db).execute("select role, password_hash from users").fetchone()
    assert row[0] == "admin" and row[1].startswith("scrypt$")
    assert "a long enough password" not in row[1]
    assert run("--username", "ada", "--role", "admin").returncode != 0
    assert run("--username", "bob", pw="short").returncode != 0
