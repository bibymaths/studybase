"""
Storage behind one interface: local files and S3 / MinIO (#47).

The same contract tests run on both backends; S3 runs against moto's
in-process fake (no MinIO needed).
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pytest

import config
import models
import storage


@pytest.fixture
def local(tmp_path) -> storage.Storage:
    return storage.LocalStorage(tmp_path / "store")


@pytest.fixture
def s3():
    """S3 storage: a real endpoint (MinIO in CI) if STORAGE_TEST_S3_ENDPOINT is set, else moto."""
    import os
    import uuid

    boto3 = pytest.importorskip("boto3")
    endpoint = os.environ.get("STORAGE_TEST_S3_ENDPOINT")
    if endpoint:
        creds = {
            "access_key_id": os.environ.get("STORAGE_TEST_S3_KEY", "minioadmin"),
            "secret_access_key": os.environ.get("STORAGE_TEST_S3_SECRET", "minioadmin"),
        }
        bucket = f"test-{uuid.uuid4().hex[:12]}"
        boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name="us-east-1",
            aws_access_key_id=creds["access_key_id"],
            aws_secret_access_key=creds["secret_access_key"],
        ).create_bucket(Bucket=bucket)
        yield storage.S3Storage(bucket=bucket, endpoint_url=endpoint, region="us-east-1", **creds)
        return
    moto = pytest.importorskip("moto")
    with moto.mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="studybase-test")
        yield storage.S3Storage(bucket="studybase-test", region="us-east-1")


@pytest.fixture(params=["local", "s3"])
def backend(request) -> storage.Storage:
    return request.getfixturevalue(request.param)


# ---------------------------------------------------------------------------
# The contract, on both backends
# ---------------------------------------------------------------------------


def test_put_then_read_back(backend):
    backend.put("studies/1/a.csv", b"x,y\n1,2\n")
    assert backend.exists("studies/1/a.csv")
    assert backend.size("studies/1/a.csv") == 8
    with backend.open("studies/1/a.csv") as fh:
        assert fh.read() == b"x,y\n1,2\n"


def test_put_from_a_stream(backend):
    backend.put("b.bin", io.BytesIO(b"\x00\x01" * 1000))
    assert backend.size("b.bin") == 2000


def test_missing_key(backend):
    assert not backend.exists("nope.csv")
    with pytest.raises(FileNotFoundError):
        backend.open("nope.csv")
    with pytest.raises(FileNotFoundError):
        backend.size("nope.csv")


def test_delete(backend):
    backend.put("gone.txt", b"bye")
    backend.delete("gone.txt")
    assert not backend.exists("gone.txt")
    backend.delete("gone.txt")  # deleting twice is fine


def test_keys_lists_everything_under_a_prefix(backend):
    for key in ("studies/1/a.csv", "studies/1/sub/b.csv", "studies/2/c.csv"):
        backend.put(key, b"1")
    assert sorted(backend.keys("studies/1/")) == ["studies/1/a.csv", "studies/1/sub/b.csv"]
    assert len(list(backend.keys())) == 3


@pytest.mark.parametrize("bad", ["../etc/passwd", "/abs/path", "a/../../b", ""])
def test_keys_cannot_escape(backend, bad):
    with pytest.raises(ValueError):
        backend.put(bad, b"x")


def test_url(local, s3):
    assert local.url("a.csv") is None  # local files are served by the API
    s3.put("a.csv", b"1")
    assert "a.csv" in s3.url("a.csv", expires_in=60)


# ---------------------------------------------------------------------------
# Choosing the backend
# ---------------------------------------------------------------------------


def test_default_backend_is_local_storage_dir(tmp_path):
    s = config.Settings(_env_file=None, storage_dir=str(tmp_path / "files"))
    backend = storage.from_settings(s)
    assert isinstance(backend, storage.LocalStorage)
    assert backend.root == (tmp_path / "files").resolve()


def test_s3_backend_needs_a_bucket():
    s = config.Settings(_env_file=None, storage_backend="s3")
    with pytest.raises(ValueError, match="S3_BUCKET_NAME"):
        storage.from_settings(s)


# ---------------------------------------------------------------------------
# Download, through the configured storage
# ---------------------------------------------------------------------------


@pytest.fixture
def configured_local(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "files"))
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    config.get_settings.cache_clear()
    storage.get_storage.cache_clear()
    yield storage.get_storage()
    config.get_settings.cache_clear()
    storage.get_storage.cache_clear()


async def _file_row(db, path: str, file_type: str = "text/csv") -> int:
    row = models.File(path=path, file_type=file_type)
    db.add(row)
    await db.commit()
    return row.id


async def test_download_streams_from_storage(client, db_session, configured_local):
    configured_local.put("studies/9/m.csv", b"a,b\n1,2\n")
    fid = await _file_row(db_session, "studies/9/m.csv")
    resp = await client.get(f"/files/{fid}")
    assert resp.status_code == 200
    assert resp.content == b"a,b\n1,2\n"
    assert 'filename="m.csv"' in resp.headers["content-disposition"]


async def test_download_of_an_absolute_legacy_path_still_works(
    client, db_session, configured_local, tmp_path
):
    """Rows from before #47 hold an absolute path on local disk; they are not rewritten."""
    legacy = tmp_path / "old" / "legacy.csv"
    legacy.parent.mkdir()
    legacy.write_bytes(b"old,data\n")
    fid = await _file_row(db_session, str(legacy))
    resp = await client.get(f"/files/{fid}")
    assert resp.status_code == 200
    assert resp.content == b"old,data\n"


async def test_download_of_a_missing_file_is_404(client, db_session, configured_local):
    fid = await _file_row(db_session, "studies/9/not-there.csv")
    assert (await client.get(f"/files/{fid}")).status_code == 404


# ---------------------------------------------------------------------------
# Ingest puts the study's files in storage
# ---------------------------------------------------------------------------


def _study_dir(tmp_path, checksum: str | None = None) -> Path:
    d = tmp_path / "study"
    d.mkdir()
    matrix = b",s1,s2\nf1,1.0,\nf2,2.0,3.0\n"
    (d / "m.csv").write_bytes(matrix)
    resource = {"filename": "m.csv", "file_type": "text/csv"}
    if checksum is not None:
        resource["checksum_md5"] = checksum
    (d / "study_manifest.json").write_text(
        json.dumps(
            {
                "study_name": "Stored study",
                "file_resources": [resource],
                "datasets": [{"name": "d", "modality": "generic", "matrix_file": "m.csv"}],
                "ontology": {"ncbi_taxon_id": 9606},
            }
        )
    )
    return d


def _run_ingest(study_dir: Path, db_file: Path, store: Path):
    import subprocess
    import sys

    api_dir = Path(__file__).resolve().parents[1]
    return subprocess.run(
        [sys.executable, str(api_dir / "scripts" / "ingest_study.py"), str(study_dir)],
        env={
            "PATH": "/usr/bin:/bin",
            "ENV_FILE": "",
            "DATABASE_URL": f"sqlite+aiosqlite:///{db_file}",
            "STORAGE_DIR": str(store),
        },
        capture_output=True,
        text=True,
        timeout=180,
    )


def test_ingest_copies_files_into_storage_with_their_checksum(tmp_path):
    import sqlite3

    study = _study_dir(tmp_path)
    md5 = hashlib.md5((study / "m.csv").read_bytes()).hexdigest()
    proc = _run_ingest(study, tmp_path / "app.db", tmp_path / "store")
    assert proc.returncode == 0, proc.stderr[-2000:]
    path, checksum, size = (
        sqlite3.connect(tmp_path / "app.db")
        .execute("select path, checksum, size_bytes from files")
        .fetchone()
    )
    assert path.startswith("studies/") and path.endswith("/m.csv")
    assert (tmp_path / "store" / path).read_bytes() == (study / "m.csv").read_bytes()
    assert checksum == md5
    assert size == (study / "m.csv").stat().st_size


def test_ingest_refuses_a_file_whose_checksum_differs(tmp_path):
    import sqlite3

    study = _study_dir(tmp_path, checksum="0" * 32)
    proc = _run_ingest(study, tmp_path / "app.db", tmp_path / "store")
    assert proc.returncode != 0
    assert "checksum" in (proc.stdout + proc.stderr).lower()
    con = sqlite3.connect(tmp_path / "app.db")
    tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    if "studies" in tables:
        assert con.execute("select count(*) from studies").fetchone() == (0,)
    stored = list((tmp_path / "store").rglob("*")) if (tmp_path / "store").exists() else []
    assert [p for p in stored if p.is_file()] == []
