"""audit_storage.py and delete_study.py work through the storage interface (#47)."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import db_migrate
import storage

API_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def world(tmp_path):
    """A migrated SQLite file, local storage, one study with stored files."""
    db = tmp_path / "app.db"
    store_dir = tmp_path / "store"
    db_migrate.upgrade_head(f"sqlite+aiosqlite:///{db}")
    store = storage.LocalStorage(store_dir)
    con = sqlite3.connect(db)
    con.execute("insert into studies (id, name, is_deleted) values (1, 's', 0)")
    con.execute(
        "insert into datasets (id, study_id, name, modality, is_deleted, version, version_tag, "
        "is_archived) values (1, 1, 'd', 'generic', 0, 1, 'v1', 0)"
    )
    rows = [
        ("studies/1/matrix.csv", 1),  # stored, linked to the dataset
        ("studies/1/notes.txt", None),  # stored, no dataset (as ingest registers them)
        ("studies/1/missing.csv", None),  # registered, not stored
    ]
    for path, dataset_id in rows:
        con.execute(
            "insert into files (path, file_type, dataset_id) values (?, 'text/plain', ?)",
            (path, dataset_id),
        )
    con.commit()
    store.put("studies/1/matrix.csv", b"m")
    store.put("studies/1/notes.txt", b"n")
    store.put("studies/2/orphan.csv", b"o")  # stored, not registered
    return {"db": db, "store": store, "store_dir": store_dir}


def _run(script: str, world, *args: str, answer: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(API_DIR / "scripts" / script), *args],
        input=answer + "\n",
        env={
            "PATH": "/usr/bin:/bin",
            "ENV_FILE": "",
            "DATABASE_URL": f"sqlite+aiosqlite:///{world['db']}",
            "STORAGE_DIR": str(world["store_dir"]),
        },
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_audit_reports_and_deletes_nothing_by_default(world):
    proc = _run("audit_storage.py", world)
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout + proc.stderr
    assert "studies/2/orphan.csv" in out
    assert "studies/1/missing.csv" in out
    assert world["store"].exists("studies/2/orphan.csv")


def test_audit_cleans_orphans_only_after_yes(world):
    _run("audit_storage.py", world, "--clean-orphans", answer="no")
    assert world["store"].exists("studies/2/orphan.csv")
    proc = _run("audit_storage.py", world, "--clean-orphans", answer="yes")
    assert proc.returncode == 0, proc.stderr
    assert not world["store"].exists("studies/2/orphan.csv")
    assert world["store"].exists("studies/1/matrix.csv")
    assert world["store"].exists("studies/1/notes.txt")


def test_delete_study_removes_its_rows_and_stored_files(world):
    proc = _run("delete_study.py", world, "1", answer="1")
    assert proc.returncode == 0, proc.stderr
    con = sqlite3.connect(world["db"])
    assert con.execute("select count(*) from studies").fetchone() == (0,)
    assert con.execute("select count(*) from datasets").fetchone() == (0,)
    assert con.execute("select count(*) from files").fetchone() == (0,)
    assert list(world["store"].keys("studies/1/")) == []
    assert world["store"].exists("studies/2/orphan.csv")  # another study's file stays


def test_delete_study_needs_the_confirmation(world):
    proc = _run("delete_study.py", world, "1", answer="2")
    assert proc.returncode != 0
    assert sqlite3.connect(world["db"]).execute("select count(*) from studies").fetchone() == (1,)
    assert world["store"].exists("studies/1/matrix.csv")
