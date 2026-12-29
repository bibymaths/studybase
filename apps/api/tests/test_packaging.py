"""The API's project file declares what the code needs, and nothing it doesn't (#32)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]


def _deps() -> list[str]:
    data = tomllib.loads((API_DIR / "pyproject.toml").read_text())
    return data["project"]["dependencies"]


def _names(deps: list[str]) -> set[str]:
    return {re.split(r"[\[<>=!~; ]", d, maxsplit=1)[0].lower() for d in deps}


def test_sqlalchemy_has_async_extra():
    assert any(re.match(r"sqlalchemy\[[^\]]*asyncio[^\]]*\]", d.lower()) for d in _deps())


def test_default_sqlite_driver_is_a_core_dependency():
    assert "aiosqlite" in _names(_deps())


def test_unused_packages_are_not_dependencies():
    assert not {"boto3", "duckdb", "aiofiles", "python-dotenv"} & _names(_deps())


def test_postgres_driver_is_optional():
    data = tomllib.loads((API_DIR / "pyproject.toml").read_text())
    assert "asyncpg" not in _names(_deps())
    assert "asyncpg" in _names(data["project"]["optional-dependencies"]["postgres"])


def test_lock_file_is_committed():
    assert (API_DIR / "uv.lock").is_file()
