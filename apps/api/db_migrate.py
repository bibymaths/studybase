"""
Run Alembic migrations for a database URL.

    python db_migrate.py                 # upgrade the configured database to head
    python db_migrate.py downgrade -1    # any alembic command and arguments

The API runs ``upgrade head`` at start-up (see ``Settings.auto_migrate``).
"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic.config import Config

from alembic import command

API_DIR = Path(__file__).resolve().parent

# Schema objects created by raw DDL in the migrations (search index, triggers),
# not by the models.  Schema comparisons skip them.
DDL_MANAGED_INDEXES = {"idx_studies_fts", "idx_studies_ontology"}
DDL_MANAGED_TABLE_PREFIX = "studies_fts"


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    """Alembic hook: leave DDL-managed objects out of autogenerate comparisons."""
    if type_ == "index" and name in DDL_MANAGED_INDEXES:
        return False
    if type_ == "table" and name and name.startswith(DDL_MANAGED_TABLE_PREFIX):
        return False
    return True


def alembic_config(url: str | None = None) -> Config:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    if url is not None:
        # ConfigParser interpolation: escape % in passwords.
        cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def run(url: str | None, *args: str) -> None:
    """Run ``alembic <args>`` against ``url`` (None: the configured database)."""
    from alembic.config import CommandLine

    cli = CommandLine()
    options = cli.parser.parse_args(list(args))
    cfg = alembic_config(url)
    cfg.cmd_opts = options
    cli.run_cmd(cfg, options)


def upgrade_head(url: str | None = None) -> None:
    command.upgrade(alembic_config(url), "head")


if __name__ == "__main__":
    run(None, *(sys.argv[1:] or ["upgrade", "head"]))
