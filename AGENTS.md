# Instructions for coding agents

Studybase is a data-catalogue template: a FastAPI API (`apps/api`, async
SQLAlchemy), a Next.js web app (`apps/web`, with `packages/ui` in an npm
workspace), SQLite by default and PostgreSQL optionally. Data types are packs
(`apps/api/packs/`). Read `docs/packs.md` and `docs/deployment.md` first.

## Rules

- **Tests first.** Write the failing test, then the change. Run the whole
  suite before pushing:
  `cd apps/api && pytest -q` (all packs) and `PACKS=none pytest -q` (the core
  alone), `ruff check . && ruff format --check .`, and from the root
  `npm run lint && npm run typecheck && npm run build`.
- **No Docker needed.** Every test runs on SQLite with no environment
  variables. PostgreSQL runs in CI (`TEST_DATABASE_URL`).
- **One schema source.** Change the models (`models.py` for the core,
  `packs/<name>/models.py` for a pack), add an Alembic migration on the right
  branch (`--head core@head` or `--head <pack>@head`), then regenerate
  `packages/db/schema.sql` (`python scripts/dump_schema.py`). Tests fail when
  models, migrations and `schema.sql` disagree.
- **The core knows no data type.** Anything specific to one kind of data goes
  in a pack: its tables, modalities, feature types, manifest and accession
  rules, value scales, seed data and tests. The core must pass with
  `PACKS=none`.
- **No silent changes to data.** Do not drop, rename, convert or fill values
  during ingest or export; a missing value stays missing (never zero). Keep
  unknown manifest keys.
- **Every write is protected and audited.** New write endpoints need a role
  (`deps.require_curator` or `deps.require_admin`) and record an audit row
  with the user (`audit.record(..., user_id=user.username)`); add them to the
  role matrix in `tests/test_auth.py`.
- **Configuration through settings.** New settings go in `apps/api/config.py`
  and `infra/.env.example`, with a comment (a test checks the example lists
  them all).
- **No new dependency without a reason** stated in the pull request; pin it
  and commit the lock file (`apps/api/uv.lock`, `package-lock.json`).
- **Commits:** Conventional Commits, one per issue where possible.
