# Conventions shared with platform-template

Studybase (this repository, the **data catalogue**) and
[platform-template](https://github.com/bibymaths/platform-template) (the **job
runner**) are two separate templates on the same stack. A project can use
either one, or both side by side: for example a catalogue of studies next to a
service that runs analyses on them, each from its own template, sharing a
database server, an identity setup and a deployment style.

They keep the choices below the same, so that someone who knows one knows the
other. This page lists each choice, where this repository implements it, and
the platform-template issue that does the same there (tracked in
[platform-template#33](https://github.com/bibymaths/platform-template/issues/33);
this side is tracked in [#48](https://github.com/bibymaths/studybase/issues/48)
and [#49](https://github.com/bibymaths/studybase/issues/49)).

"platform-template today" describes that repository on 2026-12-30, before its
own issues are done; this page does not change it.

## The shared choices

| Topic | Convention | Here | platform-template today | Counterpart |
|---|---|---|---|---|
| Init method | A plain script, `scripts/init_project.py --name … --slug …`: rewrites the template variables, refuses a dirty tree, `--dry-run`, reports every file, removes the template-only parts | `scripts/init_project.py`, `template.toml` | not yet | [#23](https://github.com/bibymaths/platform-template/issues/23) |
| Configuration | Everything from the environment or `infra/.env`, documented in `infra/.env.example`; `apps/api/.env` may override | `apps/api/config.py`, `infra/.env.example` | partly (`infra/.env.example`) | [#25](https://github.com/bibymaths/platform-template/issues/25) |
| Database | SQLite by default (no server, no Docker); PostgreSQL through `DATABASE_URL` | done | PostgreSQL default | [#18](https://github.com/bibymaths/platform-template/issues/18) |
| Schema | Alembic migrations are the one source; `packages/db/schema.sql` is generated or removed | done (generated, checked in CI) | baseline migration and a hand-written `schema.sql` | [#22](https://github.com/bibymaths/platform-template/issues/22) |
| Auth modes | `AUTH_MODE` = `none` (local requests only; refused in production), `single-user` (one admin from `ADMIN_USERNAME` / `ADMIN_PASSWORD`), `jwt` (users and passwords; the default) | `apps/api/auth.py` | stub | [#27](https://github.com/bibymaths/platform-template/issues/27) |
| Auth settings | `AUTH_MODE`, `JWT_SECRET` (32+ characters, required in production), `JWT_EXPIRE_MINUTES`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` | done | not yet | [#27](https://github.com/bibymaths/platform-template/issues/27) |
| Responses | no token `401`, expired `401`, invalid or too low a role `403` | done | not yet | [#27](https://github.com/bibymaths/platform-template/issues/27) |
| Storage | One interface (`put`, `open`, `url`, `delete`, `exists`, `size`): local files by default, S3-compatible optional (`STORAGE_BACKEND`, `S3_*`) | `apps/api/storage.py` (tested on moto, in-process and over HTTP) | local only (`ARTIFACT_STORAGE_ROOT`) | [#29](https://github.com/bibymaths/platform-template/issues/29) |
| Production check | `ENVIRONMENT=production`: refuse to start, naming what is missing | done | not yet | [#25](https://github.com/bibymaths/platform-template/issues/25) |
| CI layout | One workflow, `.github/workflows/ci.yml`: API lint; API tests on SQLite and PostgreSQL, Python 3.12 and 3.14; web lint, type check and build; docs build (strict); a template-only job that generates a project and tests it | done | no CI | [#21](https://github.com/bibymaths/platform-template/issues/21) |
| Python | 3.12 or newer; `apps/api/pyproject.toml` with hatchling; a committed `uv.lock` | done | `pyproject.toml`, Python 3.12, no lock file | [#21](https://github.com/bibymaths/platform-template/issues/21) |
| Lint | ruff, rules `E`, `F`, `I`, `UP`, line length 100; `ruff format` | done | same rules | — |
| Node.js | 20 or newer (`engines`), CI on 22; a committed `package-lock.json` | done (npm workspaces: `apps/web`, `packages/ui`) | lock file in `apps/web` | [#30](https://github.com/bibymaths/platform-template/issues/30) |
| Docs | `docs/` with `index.md`, `architecture.md`, `api-reference.md`, `deployment.md`, `new-project.md`; agent rules in `AGENTS.md` | done | `docs/`, no new-project guide | [#26](https://github.com/bibymaths/platform-template/issues/26) |

## Where the two differ on purpose

- **Roles.** Both have an admin. The catalogue adds `viewer` and `curator`
  (curation, ontology edits, dataset versions); the job runner has `user`
  (submits jobs). A shared deployment maps the same people to both.
- **Domain.** The catalogue holds studies, datasets and measurements, with
  data-type packs (`docs/packs.md`); the job runner holds tools, jobs and
  artifacts. Running analyses is not part of this template: the jobs page was
  removed for that reason.
- **Docs tool.** This repository builds its site with Zensical
  (`zensical.toml`, the owner's choice); platform-template uses MkDocs
  (`mkdocs.yml`). Both are Material-style sites built from `docs/`, and
  Zensical reads `mkdocs.yml` too, so either can move to the other.
- **Libraries.** For JWTs this repository uses PyJWT and the standard
  library's scrypt for passwords. platform-template#27 names `python-jose`
  and `passlib[bcrypt]`; `passlib` is no longer maintained and fails with
  current `bcrypt`, so this side chose differently. The settings and the
  behaviour are the same.
- **Next.js.** This repository is on Next.js 14, platform-template on 15. A
  later upgrade here would bring them level.

## Using both side by side

- **One database server**, a database for each (`DATABASE_URL`), or SQLite
  files for local work.
- **One identity setup**: the same `AUTH_MODE` and the same users; with
  `jwt`, the same `JWT_SECRET` lets one login work for both APIs.
- **One storage**: the same S3 bucket with a prefix each (`S3_PREFIX` here).
- **One deployment style**: each template's `infra/docker-compose.yml`, or
  both without Docker.
