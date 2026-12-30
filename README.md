<p align="center">
  <img src="docs/assets/images/logo.svg" alt="Logo" width="72" height="72">
</p>

<h1 align="center">Studybase</h1>

<p align="center">
  A data-catalogue template for multi-omics studies: validated manifests,
  data-type packs, quality control, curation, search and export.
</p>

<p align="center">
  <a href="https://github.com/bibymaths/studybase/actions/workflows/ci.yml"><img src="https://github.com/bibymaths/studybase/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://bibymaths.github.io/studybase/"><img src="https://img.shields.io/badge/docs-online-0f766e" alt="Docs"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-0f766e" alt="Python 3.12+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-d97706" alt="MIT licence"></a>
</p>

---

Studybase turns heterogeneous omics studies into **analysis-ready datasets**.
It's a FastAPI API with a Next.js web app. It runs on **SQLite with local
files** (no Docker, no root) and moves to PostgreSQL and S3 when you're ready.

- **Studies → datasets → samples, features and measurements**, with timepoints,
  files, provenance, annotations and dataset versions.
- **Manifests checked at ingest**, against a published JSON Schema. Nothing
  is dropped or changed: a missing value stays missing.
- **Data-type packs** (RNA-seq, PTM, time series, proteomics, metabolomics,
  lipidomics, single-cell RNA-seq, variants, epigenomics, DNA methylation,
  microbiome), or a pack of your own.
- **QC with a threshold you set, a curator dashboard, logins and roles**, and
  every change in the audit log.
- **Ranked search, export and trajectories** that say how they normalised.

## Use this template

1. **Use this template → Create a new repository**, then clone it.
2. Give it your name. The script rewrites the template's names, licence
   holder, contact and packs, and removes the template-only files:

   ```bash
   python scripts/init_project.py --name "Acme Omics" --slug acme-omics \
       --author "Ada Lovelace" --email ada@acme.example --repository acme/acme-omics
   git diff && git commit -am "Initialise from the template"
   ```

3. Follow **[Start a new project](docs/new-project.md)**: configure, choose
   packs, ingest a first study, curate, export, deploy.

## Quick start

```bash
cd apps/api && uv sync && uv run uvicorn main:app   # API: http://localhost:8000 (docs at /docs)
npm ci && npm run dev                               # web: http://localhost:3000 (from the repository root)
```

Docker instead: `cd infra && docker compose up --build -d`.

## Documentation

| | |
|---|---|
| [Start a new project](docs/new-project.md) | from the template to a running catalogue |
| [Deployment](docs/deployment.md) | SQLite or PostgreSQL, storage, logins and roles, configuration |
| [Packs](docs/packs.md) | the built-in data types and writing your own |
| [Data ingestion](docs/data-ingestion.md) | manifests, rules, the JSON Schema |
| [Operations](docs/operations.md) | backups, maintenance, lifecycle and Docker scripts |
| [Architecture](docs/architecture.md) · [API](docs/api-reference.md) · [Development](docs/development.md) | how it works and how to work on it |

All of it is online at **https://bibymaths.github.io/studybase/**.

## Sibling template

[platform-template](https://github.com/bibymaths/platform-template) is the job
runner on the same stack. Studybase catalogues data; the job runner runs
analyses. Use either, or both side by side: one database server, one login
with the same `JWT_SECRET`, and one S3 bucket with a prefix each. The shared
conventions are in [docs/conventions.md](docs/conventions.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), the [code of conduct](CODE_OF_CONDUCT.md)
and [SECURITY.md](SECURITY.md). Licence: MIT ([LICENSE](LICENSE)); see also the
[scientific disclaimer](DISCLAIMER.md).
