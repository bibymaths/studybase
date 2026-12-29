"""
Run Alembic migrations for a database URL.

    python db_migrate.py                 # upgrade: the core and the enabled packs
    python db_migrate.py downgrade -1    # any alembic command and arguments

The API runs :func:`upgrade_head` (the core and the enabled packs) at start-up
(see ``Settings.auto_migrate``).
"""

from __future__ import annotations

import os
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
    """Alembic config for ``url``.

    Alembic sees the migrations of every available pack, switched on or not, so
    a database that once had a pack keeps a history Alembic can read.
    """
    import packkit

    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    pack_dirs = [p.migrations for p in packkit.available_packs().values() if p.migrations]
    locations = [API_DIR / "alembic" / "versions", *pack_dirs]
    cfg.set_main_option("version_locations", os.pathsep.join(str(p) for p in locations))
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


def upgrade_head(url: str | None = None, packs: list | None = None) -> None:
    """Apply the core migrations and those of ``packs`` (default: the enabled ones).

    Packs that are switched off are left alone: their tables are neither added
    nor removed.
    """
    import packkit

    cfg = alembic_config(url)
    command.upgrade(cfg, "core@head")
    for pack in packkit.enabled() if packs is None else packs:
        if pack.migrations is not None:
            command.upgrade(cfg, f"{pack.name}@head")


if __name__ == "__main__":
    if sys.argv[1:]:
        run(None, *sys.argv[1:])
    else:
        upgrade_head()
