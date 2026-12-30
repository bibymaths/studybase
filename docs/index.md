---
hide:
  - navigation
  - toc
---

<div class="sb-hero" markdown>

![Logo](assets/images/logo.svg)

# Studybase

A data-catalogue template that standardises multi-omics studies into
analysis-ready datasets: validated manifests, data-type packs, quality
control, curation, search and export. It runs on SQLite with local files,
with no Docker or root needed, and moves to PostgreSQL and S3 when you're ready.

[Start a new project](new-project.md){ .md-button .md-button--primary }
[See it on GitHub](https://github.com/bibymaths/studybase){ .md-button }

</div>

<div class="grid cards" markdown>

-   :material-rocket-launch:{ .lg .middle } **Start a new project**

    ---

    From the template to a running catalogue with a first study, in nine steps.

    [:octicons-arrow-right-24: New project](new-project.md)

-   :material-server:{ .lg .middle } **Deploy**

    ---

    SQLite or PostgreSQL, local files or S3, with Docker or without, plus logins and roles.

    [:octicons-arrow-right-24: Deployment](deployment.md)

-   :material-puzzle:{ .lg .middle } **Packs**

    ---

    Eleven built-in data types, from RNA-seq to microbiome, and a guide to writing your own.

    [:octicons-arrow-right-24: Packs](packs.md)

-   :material-file-upload:{ .lg .middle } **Ingest data**

    ---

    One manifest per study, checked against a published JSON Schema before anything is stored.

    [:octicons-arrow-right-24: Data ingestion](data-ingestion.md)

-   :material-api:{ .lg .middle } **API**

    ---

    Studies, datasets, matrices, ranked search, trajectories, curation and the audit log.

    [:octicons-arrow-right-24: API reference](api-reference.md)

-   :material-source-branch:{ .lg .middle } **Contribute**

    ---

    How the code is laid out, how to work on it, and the conventions it shares with its sibling template.

    [:octicons-arrow-right-24: Development](development.md)

</div>

## What you get

- **Studies → datasets → samples, features and measurements**, with timepoints,
  files, provenance, annotations and dataset versions.
- **Manifests checked at ingest:** ontology terms, repository accessions and
  each pack's rules. Nothing is dropped or changed: a missing value stays missing.
- **Data-type packs:** RNA-seq, PTM, time series, proteomics, metabolomics,
  lipidomics, single-cell RNA-seq, variants, epigenomics, DNA methylation and
  microbiome. Switch on all of them, a few, or none.
- **Quality control and curation:** missing-value checks with a threshold you
  set, ontology completeness, and a curator dashboard.
- **Logins and roles** (viewer, curator, admin), with every change recorded
  in the audit log.
- **Ranked search, export and trajectories** that say how they normalised.

## Quick start (no Docker)

```bash
cd apps/api && uv sync && uv run uvicorn main:app    # API at http://localhost:8000
npm ci && npm run dev                                # web at http://localhost:3000 (run from the repository root)
```

Then follow [Start a new project](new-project.md).

## Sibling template

[platform-template](https://github.com/bibymaths/platform-template) is the job
runner on the same stack. Use either template, or both side by side; they
share the conventions listed in [Conventions](conventions.md).
