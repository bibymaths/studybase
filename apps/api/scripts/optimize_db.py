"""
Reclaim space and refresh planner statistics, without Docker.

    python scripts/optimize_db.py

* SQLite: ``VACUUM`` and ``ANALYZE``.
* PostgreSQL: ``VACUUM (ANALYZE)`` on every table.

The database comes from DATABASE_URL (or infra/.env, apps/api/.env), as for
the API.  Data is not changed.  With Docker Compose, use
infra/docker/optimize_db.sh instead.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

_API_DIR = Path(__file__).resolve().parent.parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from config import get_settings  # noqa: E402
from database import create_engine_for  # noqa: E402


async def optimize(url: str) -> list[str]:
    backend = make_url(url).get_backend_name()
    if backend == "sqlite":
        statements = ["VACUUM", "ANALYZE"]
    elif backend == "postgresql":
        statements = ["VACUUM (ANALYZE)"]
    else:
        raise SystemExit(f"optimize_db: unsupported database backend {backend!r}")
    # VACUUM cannot run inside a transaction.
    engine = create_engine_for(url, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as conn:
            for statement in statements:
                await conn.execute(text(statement))
    finally:
        await engine.dispose()
    return statements


def main() -> int:
    url = os.environ.get("DATABASE_URL") or get_settings().database_url
    for statement in asyncio.run(optimize(url)):
        print(f"ran {statement}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
