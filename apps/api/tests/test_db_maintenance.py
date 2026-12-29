"""Backup and optimize without Docker: SQLite and PostgreSQL (#44)."""

from __future__ import annotations

import importlib.util
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]


def _load(name: str):
    path = API_DIR / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def sqlite_db(tmp_path) -> Path:
    db = tmp_path / "app.db"
    con = sqlite3.connect(db)
    con.execute("create table studies (id integer primary key, name text)")
    con.executemany("insert into studies (name) values (?)", [("a",), ("b",), (None,)])
    con.commit()
    con.close()
    return db


def _run(script: str, *args: str, url: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(API_DIR / "scripts" / f"{script}.py"), *args],
        env={"PATH": "/usr/bin:/bin", "DATABASE_URL": url, "ENV_FILE": ""},
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_sqlite_backup_is_a_complete_copy(sqlite_db, tmp_path):
    out = tmp_path / "backups" / "copy.db"
    proc = _run("backup_db", str(out), url=f"sqlite+aiosqlite:///{sqlite_db}")
    assert proc.returncode == 0, proc.stderr
    rows = sqlite3.connect(out).execute("select id, name from studies order by id").fetchall()
    assert rows == [(1, "a"), (2, "b"), (3, None)]


def test_sqlite_backup_refuses_to_overwrite(sqlite_db, tmp_path):
    out = tmp_path / "copy.db"
    out.write_text("keep me")
    proc = _run("backup_db", str(out), url=f"sqlite+aiosqlite:///{sqlite_db}")
    assert proc.returncode != 0
    assert out.read_text() == "keep me"


def test_sqlite_optimize_keeps_the_data(sqlite_db):
    proc = _run("optimize_db", url=f"sqlite+aiosqlite:///{sqlite_db}")
    assert proc.returncode == 0, proc.stderr
    assert "VACUUM" in proc.stdout
    assert sqlite3.connect(sqlite_db).execute("select count(*) from studies").fetchone() == (3,)


def test_postgres_backup_command_keeps_the_password_out_of_argv():
    mod = _load("backup_db")
    argv, env = mod.pg_dump_command(
        "postgresql+asyncpg://user:s3cret@db.example:5433/studybase_db", Path("/tmp/x.dump")
    )
    assert argv[0] == "pg_dump"
    assert "s3cret" not in " ".join(argv)
    assert env["PGPASSWORD"] == "s3cret"
    assert {"--host=db.example", "--port=5433", "--username=user", "--format=custom"} <= set(argv)
    assert argv[-1] == "studybase_db"


def test_memory_database_is_refused():
    proc = _run("backup_db", "/tmp/never.db", url="sqlite+aiosqlite:///:memory:")
    assert proc.returncode != 0
