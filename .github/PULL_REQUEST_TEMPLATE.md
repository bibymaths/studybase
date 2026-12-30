## What changed

<!-- What and why. -->

Closes #

## Tests

<!-- The exact commands and their counts (passed, failed, skipped). -->

| Command | Result |
|---|---|
| `cd apps/api && uv run pytest -q` | |
| `PACKS=none uv run pytest -q` | |
| `npm run lint && npm run typecheck && npm run build` | |

## Not run

<!-- e.g. PostgreSQL locally, S3/MinIO, the Docker stack, a browser against the live API. -->

## Checklist

- [ ] Tests written first; the whole suite passes
- [ ] Schema changes: models, a migration on the right branch, `schema.sql` regenerated
- [ ] Data-type specific code is in a pack; the core passes with `PACKS=none`
- [ ] No silent changes to data (nothing dropped, renamed, converted or filled)
- [ ] New settings are in `infra/.env.example`; new dependencies have a reason, a pin and the lock file
