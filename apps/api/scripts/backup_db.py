"""
Back up the configured database, without Docker.

    python scripts/backup_db.py [OUTPUT]

* SQLite: a consistent copy made with SQLite's online backup API (safe while
  the API is running).  Default OUTPUT: backups/app-<timestamp>.db
* PostgreSQL: ``pg_dump --format=custom`` (needs the PostgreSQL client tools).
  Default OUTPUT: backups/<database>-<timestamp>.dump; restore with pg_restore.

The database comes from DATABASE_URL (or infra/.env, apps/api/.env), as for
the API.  An existing OUTPUT is never overwritten.  Back up STORAGE_DIR too.
With Docker Compose, use infra/docker/backup.sh instead.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

_API_DIR = Path(__file__).resolve().parent.parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

from sqlalchemy.engine import make_url  # noqa: E402

from config import get_settings  # noqa: E402


def sqlite_path(url: str) -> Path:
    database = make_url(url).database
    if not database or database == ":memory:":
        raise SystemExit("backup_db: an in-memory SQLite database cannot be backed up")
    return Path(database)


def pg_dump_command(url: str, output: Path) -> tuple[list[str], dict[str, str]]:
    """pg_dump's arguments and environment; the password goes in PGPASSWORD."""
    u = make_url(url)
    argv = ["pg_dump", "--format=custom", f"--file={output}"]
    if u.host:
        argv.append(f"--host={u.host}")
    if u.port:
        argv.append(f"--port={u.port}")
    if u.username:
        argv.append(f"--username={u.username}")
    argv.append(u.database or "")
    env = dict(os.environ)
    if u.password:
        env["PGPASSWORD"] = u.password
    return argv, env


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up the configured database.")
    parser.add_argument("output", nargs="?", help="Backup file (default under backups/)")
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL") or get_settings().database_url
    backend = make_url(url).get_backend_name()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")

    if backend == "sqlite":
        source = sqlite_path(url)
        output = Path(args.output or f"backups/{source.stem}-{stamp}.db")
        if output.exists():
            raise SystemExit(f"backup_db: {output} exists; not overwriting it")
        output.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(source) as src, sqlite3.connect(output) as dst:
            src.backup(dst)
    elif backend == "postgresql":
        output = Path(args.output or f"backups/{make_url(url).database}-{stamp}.dump")
        if output.exists():
            raise SystemExit(f"backup_db: {output} exists; not overwriting it")
        output.parent.mkdir(parents=True, exist_ok=True)
        argv, env = pg_dump_command(url, output)
        subprocess.run(argv, env=env, check=True)
    else:
        raise SystemExit(f"backup_db: unsupported database backend {backend!r}")
    print(f"backup written to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
