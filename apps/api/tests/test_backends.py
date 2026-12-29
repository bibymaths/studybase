"""
SQLite is the default backend; PostgreSQL stays supported (#34).

These tests run on whatever backend the suite runs on (SQLite locally,
SQLite and PostgreSQL in CI), except where marked SQLite-only.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

import models


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Defaults and engine set-up
# ---------------------------------------------------------------------------


def test_default_database_is_sqlite_file(monkeypatch):
    from config import Settings

    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.database_url == "sqlite+aiosqlite:///./data/app.db"
    assert settings.storage_dir == "./storage"


async def test_sqlite_engine_creates_parent_dir_and_enforces_foreign_keys(tmp_path):
    from database import create_engine_for

    db_file = tmp_path / "nested" / "app.db"
    engine = create_engine_for(f"sqlite+aiosqlite:///{db_file}")
    try:
        async with engine.connect() as conn:
            fk = (await conn.execute(text("PRAGMA foreign_keys"))).scalar_one()
        assert fk == 1
        assert db_file.parent.is_dir()
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Study full-text search: word and stem matching on both backends
# ---------------------------------------------------------------------------


async def _study(db: AsyncSession, name: str, description: str | None = None) -> models.Study:
    s = models.Study(name=name, description=description, created_at=_now(), updated_at=_now())
    db.add(s)
    await db.commit()
    return s


async def _search_names(client: AsyncClient, q: str, fields: str | None = None) -> list[str]:
    params = {"q": q, "limit": 100}
    if fields:
        params["fields"] = fields
    resp = await client.get("/search", params=params)
    assert resp.status_code == 200, resp.text
    return [s["name"] for s in resp.json()["data"]]


async def test_search_matches_word_stems(client, db_session):
    await _study(db_session, "Fts Running Cohorts Qzx")
    assert "Fts Running Cohorts Qzx" in await _search_names(client, "run")


async def test_search_needs_every_word(client, db_session):
    await _study(db_session, "Fts Liver Atlas Qzy", "hepatocyte profiling")
    assert "Fts Liver Atlas Qzy" in await _search_names(client, "liver hepatocyte")
    assert "Fts Liver Atlas Qzy" not in await _search_names(client, "liver kidney")


async def test_search_matches_words_not_substrings(client, db_session):
    await _study(db_session, "Fts Cardiomyopathy Qzw")
    assert "Fts Cardiomyopathy Qzw" not in await _search_names(client, "myopath")


async def test_search_scoped_to_one_field(client, db_session):
    await _study(db_session, "Fts Scoped Qzv", "zebrafishqzv")
    assert "Fts Scoped Qzv" not in await _search_names(client, "zebrafishqzv", fields="study")
    assert "Fts Scoped Qzv" in await _search_names(client, "zebrafishqzv", fields="description")


async def test_search_index_follows_edits_and_deletes(client, db_session):
    s = await _study(db_session, "Fts Oldname Qzu")
    s.name = "Fts Newname Qzu"
    await db_session.commit()
    assert "Fts Newname Qzu" in await _search_names(client, "newname")
    assert await _search_names(client, "oldname qzu") == []

    await db_session.delete(s)
    await db_session.commit()
    assert await _search_names(client, "newname qzu") == []


@pytest.mark.parametrize("q", ['"', 'a"b', "NEAR(", "*", "name:x", "-", "AND OR NOT", "()"])
async def test_search_query_syntax_is_not_interpreted(client, q):
    resp = await client.get("/search", params={"q": q})
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# JSON columns keep their values exactly, on both backends
# ---------------------------------------------------------------------------

JSON_VALUE = {
    "text": "Ünïcode – ✓",
    "int": 9606,
    "float": 0.125,
    "neg": -3.5,
    "bool": False,
    "null": None,
    "list": [1, "two", None, {"three": 3}],
    "nested": {"a": {"b": []}},
}


async def test_json_columns_round_trip(db_session):
    study = models.Study(
        name="Json Roundtrip",
        publication=JSON_VALUE,
        ontology=JSON_VALUE,
        accessions=JSON_VALUE,
        created_at=_now(),
        updated_at=_now(),
    )
    db_session.add(study)
    await db_session.flush()
    ds = models.Dataset(
        study_id=study.id,
        name="J",
        modality="rna_seq",
        dataset_qc_metrics=JSON_VALUE,
        created_at=_now(),
        updated_at=_now(),
    )
    db_session.add(ds)
    await db_session.flush()
    sample = models.Sample(
        dataset_id=ds.id, name="J", meta=JSON_VALUE, created_at=_now(), updated_at=_now()
    )
    feature = models.Feature(dataset_id=ds.id, name="J", feature_type="gene", meta=JSON_VALUE)
    log = models.AuditLog(
        table_name="t",
        record_id=1,
        operation="UPDATE",
        old_data=JSON_VALUE,
        new_data=None,
        changed_at=_now(),
    )
    db_session.add_all([sample, feature, log])
    await db_session.commit()
    ids = (study.id, ds.id, sample.id, feature.id, log.id)
    db_session.expire_all()

    study = await db_session.get(models.Study, ids[0])
    assert study.publication == JSON_VALUE
    assert study.ontology == JSON_VALUE
    assert study.accessions == JSON_VALUE
    assert (await db_session.get(models.Dataset, ids[1])).dataset_qc_metrics == JSON_VALUE
    assert (await db_session.get(models.Sample, ids[2])).meta == JSON_VALUE
    assert (await db_session.get(models.Feature, ids[3])).meta == JSON_VALUE
    log = await db_session.get(models.AuditLog, ids[4])
    assert log.old_data == JSON_VALUE
    assert log.new_data is None


async def test_json_null_column_stays_null(db_session):
    study = models.Study(name="Json Null", ontology=None, created_at=_now(), updated_at=_now())
    db_session.add(study)
    await db_session.commit()
    rows = await db_session.execute(
        select(models.Study.id).where(models.Study.id == study.id, models.Study.ontology.is_(None))
    )
    assert rows.scalar_one() == study.id


async def test_ontology_filter_matches_numbers_and_strings(client, db_session):
    s = models.Study(
        name="Ontology Types Qzt",
        ontology={"ncbi_taxon_id": 10091, "tissue": "liverqzt"},
        created_at=_now(),
        updated_at=_now(),
    )
    db_session.add(s)
    await db_session.commit()
    for params in ({"ncbi_taxon_id": "10091"}, {"tissue": "liverqzt"}):
        resp = await client.get("/search", params={**params, "limit": 100})
        assert "Ontology Types Qzt" in [x["name"] for x in resp.json()["data"]], params


# ---------------------------------------------------------------------------
# Admin scripts start, and default to the same database as the API
# ---------------------------------------------------------------------------

SCRIPTS = ["ingest_study.py", "delete_study.py", "update_metadata.py", "audit_storage.py"]


@pytest.mark.parametrize("script", SCRIPTS)
def test_script_starts(script):
    import os
    import subprocess
    import sys
    from pathlib import Path

    api_dir = Path(__file__).resolve().parents[1]
    env = {k: v for k, v in os.environ.items() if k not in {"DATABASE_URL", "PYTHONPATH"}}
    proc = subprocess.run(
        [sys.executable, str(api_dir / "scripts" / script), "--help"],
        cwd=api_dir.parent.parent,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # ingest_study and delete_study parse argv by hand and reject "--help" with a
    # usage error; what matters is that they import and run without a traceback.
    assert "Traceback" not in proc.stderr, proc.stderr


@pytest.mark.parametrize("script", SCRIPTS)
def test_script_database_url_defaults_to_settings(script, monkeypatch):
    import importlib.util
    from pathlib import Path

    from config import get_settings

    monkeypatch.delenv("DATABASE_URL", raising=False)
    path = Path(__file__).resolve().parents[1] / "scripts" / script
    spec = importlib.util.spec_from_file_location(f"_script_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod._get_database_url() == get_settings().database_url


# ---------------------------------------------------------------------------
# Ranked search: with a text query, studies come back by relevance
# ---------------------------------------------------------------------------


async def _search(client: AsyncClient, **params) -> dict:
    resp = await client.get("/search", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_search_ranks_better_matches_first(client, db_session):
    # Created first, so ordering by id would put it first.
    weak = await _study(
        db_session,
        "Rkqa Weak Match",
        "A long description of many unrelated things that mentions zorblat only "
        "once among a lot of other words about tissues, cohorts and methods.",
    )
    strong = await _study(db_session, "Rkqa Zorblat Atlas", "zorblat zorblat zorblat")
    body = await _search(client, q="zorblat", limit=100)
    ids = [s["id"] for s in body["data"]]
    assert ids.index(strong.id) < ids.index(weak.id)
    assert body["order"] == "relevance"
    scores = {s["id"]: s["relevance"] for s in body["data"]}
    assert scores[strong.id] > scores[weak.id]


async def test_ranked_pages_cover_every_match_once(client, db_session):
    made = []
    for n in range(1, 6):
        made.append(await _study(db_session, f"Rkqb Page {n}", " ".join(["quillon"] * n)))
    seen: list[int] = []
    scores: list[float] = []
    cursor = None
    for _ in range(10):
        params = {"q": "quillon", "limit": 2}
        if cursor is not None:
            params["cursor"] = cursor
        body = await _search(client, **params)
        seen += [s["id"] for s in body["data"]]
        scores += [s["relevance"] for s in body["data"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert sorted(seen) == sorted(s.id for s in made)
    assert len(seen) == len(set(seen))
    assert scores == sorted(scores, reverse=True)


async def test_search_without_text_keeps_id_order(client, db_session):
    await _study(db_session, "Rkqc Plain")
    body = await _search(client, limit=100)
    assert body["order"] == "id"
    ids = [s["id"] for s in body["data"]]
    assert ids == sorted(ids)
    assert all(s.get("relevance") is None for s in body["data"])
