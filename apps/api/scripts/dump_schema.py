"""
Write packages/db/schema.sql: the PostgreSQL DDL of all migrations.

    python scripts/dump_schema.py           # regenerate
    python scripts/dump_schema.py --check   # exit 1 if schema.sql is out of date

schema.sql is for reading and review only; databases are built with
``python db_migrate.py``.  The output comes from Alembic's offline
mode, so no database is needed.
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from alembic import command  # noqa: E402
from db_migrate import alembic_config  # noqa: E402

SCHEMA_SQL = API_DIR.parent.parent / "packages" / "db" / "schema.sql"

HEADER = """\
-- GENERATED FILE: do not edit.
--
-- The PostgreSQL schema produced by the Alembic migrations in
-- apps/api/alembic/versions and apps/api/packs/*/migrations (all packs on).  Regenerate with:
--     python apps/api/scripts/dump_schema.py
-- Build a database with:  python apps/api/db_migrate.py

"""


def render() -> str:
    buffer = io.StringIO()
    # The schema with every available pack, whatever PACKS says.
    cfg = alembic_config("postgresql+asyncpg://offline/schema")
    cfg.output_buffer = buffer
    command.upgrade(cfg, "heads", sql=True)
    body = "\n".join(line.rstrip() for line in buffer.getvalue().splitlines())
    return HEADER + body.strip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if schema.sql is stale")
    args = parser.parse_args()
    text = render()
    if args.check:
        current = SCHEMA_SQL.read_text() if SCHEMA_SQL.exists() else ""
        if current != text:
            print(f"{SCHEMA_SQL} is out of date: run python apps/api/scripts/dump_schema.py")
            return 1
        return 0
    SCHEMA_SQL.write_text(text)
    print(f"wrote {SCHEMA_SQL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
