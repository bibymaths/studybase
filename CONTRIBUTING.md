# Contributing to Studybase

Thank you for helping. This page says how to set up, what a change needs, and
how to propose it. The rules for coding agents in [AGENTS.md](AGENTS.md) apply
to everyone.

## Set up (no Docker needed)

```bash
cd apps/api
uv sync --extra dev            # or: python -m venv .venv && pip install -e ".[dev]"
uv run pytest -q               # SQLite, no environment variables
cd ../.. && npm ci             # the web app and packages/ui (npm workspaces)
```

See [docs/deployment.md](docs/deployment.md) to run the API and the web app.

## What a change needs

- **A test first.** Write the failing test, then the change.
- **The whole suite, before you push:**
  ```bash
  cd apps/api
  uv run pytest -q                     # all packs
  PACKS=none uv run pytest -q          # the core alone
  uv run ruff check . && uv run ruff format --check .
  cd ../.. && npm run lint && npm run typecheck && npm run build
  ```
- **Schema changes** go in the models and an Alembic migration on the right
  branch, then `python apps/api/scripts/dump_schema.py`.
- **Data-type specific code** goes in a pack ([docs/packs.md](docs/packs.md)),
  never in the core.
- **No silent changes to data:** nothing is dropped, renamed, converted or
  filled during ingest or export; a missing value stays missing.
- **New dependencies** need a reason in the pull request, a pin and the
  updated lock file.

## Proposing it

1. Open an issue first for anything larger than a small fix, so we can agree
   on the approach (use the forms: bug, feature, or a new pack).
2. Work on a branch; use [Conventional Commits](https://www.conventionalcommits.org)
   (`feat:`, `fix:`, `docs:`, ...), one commit per change where you can.
3. Open a pull request and fill in its template: what changed, which issues it
   closes, the test commands and their counts, and what you could not run.
4. CI must pass; a maintainer reviews and merges.

By contributing you agree that your contribution is licensed under the
project's [MIT licence](LICENSE), and to follow the
[code of conduct](CODE_OF_CONDUCT.md).
