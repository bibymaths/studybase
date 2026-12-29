"""
Core and data-type packs (#39).

The core knows studies, datasets, samples, features, measurements and files.
Packs add data types: their tables (with migrations), modalities, feature
types, an optional router, web view and seed data.  PACKS in .env selects
them: "all" (the default), "none", or a comma-separated list.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import packkit

API_DIR = Path(__file__).resolve().parents[1]
BUILT_IN = {"rnaseq", "ptm", "timeseries"}


def test_built_in_packs_are_discovered():
    assert BUILT_IN <= set(packkit.available_packs())


@pytest.mark.parametrize(
    ("setting", "expected"),
    [
        ("", set()),
        ("none", set()),
        ("ptm", {"ptm"}),
        (" rnaseq , timeseries ", {"rnaseq", "timeseries"}),
    ],
)
def test_packs_setting_selects_packs(setting, expected):
    assert {p.name for p in packkit.select(setting)} == expected


def test_all_selects_every_available_pack():
    # A project may add packs of its own: "all" is every available one.
    assert {p.name for p in packkit.select("all")} == set(packkit.available_packs())


def test_unknown_pack_is_an_error_naming_the_known_ones():
    with pytest.raises(ValueError, match="rnaseq"):
        packkit.select("rnaseq,no_such_pack")


def test_default_is_all_packs(monkeypatch):
    from config import Settings

    monkeypatch.delenv("PACKS", raising=False)
    assert Settings(_env_file=None).packs == "all"


def test_modalities_map_to_their_default_feature_type():
    packs = packkit.select("all")
    assert packkit.default_feature_type("rna_seq", packs) == "gene"
    assert packkit.default_feature_type("ptm", packs) == "ptm_site"
    assert packkit.default_feature_type("time_series", packs) == "custom"
    assert packkit.default_feature_type("rna_seq", packkit.select("ptm")) is None


def test_core_feature_type_is_always_known():
    assert packkit.feature_types(packkit.select("none")) == {"custom"}
    assert {"gene", "transcript", "protein", "peptide", "ptm_site", "custom"} <= (
        packkit.feature_types(packkit.select("all"))
    )


async def test_packs_endpoint_lists_enabled_packs(client):
    resp = await client.get("/packs")
    assert resp.status_code == 200
    by_name = {p["name"]: p for p in resp.json()["data"]}
    assert set(by_name) == {p.name for p in packkit.enabled()}
    if "rnaseq" in by_name:
        assert by_name["rnaseq"]["modalities"] == {"rna_seq": {"feature_type": "gene"}}
        assert "gene_features" in by_name["rnaseq"]["tables"]


def _run_core_only(code: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PACKS": "none"}
    env.pop("DATABASE_URL", None)
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=API_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_core_alone_has_no_pack_tables():
    proc = _run_core_only(
        "import main, models\n"
        "from database import Base\n"
        "tables = set(Base.metadata.tables)\n"
        "pack_tables = {'gene_features', 'transcript_features', 'expression_measurements',"
        " 'proteins', 'peptides', 'ptm_sites', 'ptm_measurements'}\n"
        "assert not tables & pack_tables, tables & pack_tables\n"
        "assert {'studies', 'datasets', 'features', 'measurements'} <= tables\n"
    )
    assert proc.returncode == 0, proc.stderr


def test_core_alone_passes_the_core_suite():
    """The core tests pass with no packs switched on."""
    if os.environ.get("PACKS", "all") == "none":
        pytest.skip("already running core-only")
    if os.environ.get("TEST_DATABASE_URL"):
        # The child run would share (and reset) the same server database; CI
        # runs the core alone as a job of its own.
        pytest.skip("only on the default in-memory SQLite")
    env = {**os.environ, "PACKS": "none"}
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests",
            "--deselect",
            "tests/test_packs.py::test_core_alone_passes_the_core_suite",
        ],
        cwd=API_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-2000:]


async def test_switching_a_pack_off_keeps_migrations_working(tmp_path):
    """A database migrated with a pack still migrates once that pack is off.

    Its tables stay (nothing is dropped), and Alembic can still read its history.
    """
    import asyncio

    from sqlalchemy import inspect

    import db_migrate
    from database import create_engine_for

    url = f"sqlite+aiosqlite:///{tmp_path / 'switch.db'}"
    await asyncio.to_thread(db_migrate.upgrade_head, url, packkit.select("all"))
    await asyncio.to_thread(db_migrate.upgrade_head, url, packkit.select("ptm"))
    engine = create_engine_for(url)
    try:
        async with engine.connect() as conn:
            tables = set(await conn.run_sync(lambda c: inspect(c).get_table_names()))
    finally:
        await engine.dispose()
    assert {"gene_features", "ptm_sites"} <= tables


def test_pack_tables_are_known_without_loading_models_first():
    """describe() works in a fresh process, before anything imported models.py."""
    proc = subprocess.run(
        [sys.executable, "-c", "import packkit; print(packkit.select('rnaseq')[0].tables())"],
        cwd=API_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert "gene_features" in proc.stdout, proc.stderr
