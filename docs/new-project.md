# Start a new project

From the template to a running catalogue with a first study, with Docker or
without. Commands run from the repository root unless a step says otherwise.

## 1. Create the repository

On GitHub, open the template and choose **Use this template → Create a new
repository**. Clone your new repository.

## 2. Give it your name

```bash
python scripts/init_project.py --name "Acme Omics" --slug acme-omics \
    --author "Ada Lovelace" --email ada@acme.example --repository acme/acme-omics \
    --packs all
git diff            # review what changed
git commit -am "Initialise Acme Omics from the template"
```

It replaces the template's names (project, Python package, npm scope,
database, repository, docs URL), the licence holder and the contact email,
sets the packs, and removes the template-only files. `--dry-run` shows the
changes first; `--help` lists every option.

Then, by hand:

- fill in the bracketed fields of `TERMS_OF_USE.md` (operator, contact,
  effective date, jurisdiction);
- add your photo and links to `apps/web/src/project.config.ts`, if you want
  them on the About page.

Protect the default branch with the template's rulesets (pull requests, CI
must pass, no force pushes; see `.github/rulesets/README.md`):

```bash
gh api -X POST repos/acme/acme-omics/rulesets --input .github/rulesets/main.json
gh api -X POST repos/acme/acme-omics/rulesets --input .github/rulesets/release-tags.json
```

## 3. Configure

```bash
cp infra/.env.example infra/.env
```

Every value is optional in development. The ones a new project usually sets:

| Setting | Why |
|---|---|
| `ADMIN_API_KEY` | needed for every write, the curator dashboard and the audit log |
| `PACKS` | which data types the catalogue accepts (step 4) |
| `DATABASE_URL` | PostgreSQL instead of the default SQLite file |
| `QC_MISSING_THRESHOLD_PCT` | the share of missing values that flags a dataset for review (default 50) |
| `PROJECT_NAME` | shown in the API docs and the web app |

## 4. Choose the packs

`PACKS=all` (the default) accepts every built-in data type; `PACKS=rnaseq,timeseries`
only those; `PACKS=none` the core alone (`generic` datasets). See
[Packs](packs.md) for what each provides and how to write your own.

## 5. Start it

Without Docker (Python 3.12+, Node.js 20+):

```bash
cd apps/api && python -m venv .venv && source .venv/bin/activate
pip install -e .                 # add ".[postgres]" for PostgreSQL
uvicorn main:app --reload        # migrates the database, serves http://localhost:8000
```

```bash
npm ci                           # in a second terminal, from the repository root
npm run dev                      # http://localhost:3000
```

With Docker: `cd infra && docker compose up --build -d`. See
[Deployment](deployment.md) for both.

## 6. Ingest a first study

A study is a directory with a `study_manifest.json` and the files it names.
A matrix has features as rows and samples as columns; an empty cell is a
missing value and stays missing.

```bash
mkdir -p first_study && cd first_study
cat > matrix.csv <<'CSV'
,sample_1,sample_2,sample_3
feature_a,1.5,2.0,1.8
feature_b,0.2,,0.4
CSV
cat > study_manifest.json <<'JSON'
{
  "study_name": "My first study",
  "description": "Two features in three samples.",
  "file_resources": [{"filename": "matrix.csv", "file_type": "text/csv"}],
  "datasets": [{"name": "First dataset", "modality": "generic", "matrix_file": "matrix.csv"}],
  "ontology": {"ncbi_taxon_id": 9606}
}
JSON
cd ..
python apps/api/scripts/ingest_study.py first_study
```

Check the manifest first, without the API, with any JSON Schema validator and
`docs/study_manifest.schema.json` (or `GET /manifest/schema`). Pack modalities
add their own rules, such as an accession; see the
[ingestion guide](data-ingestion.md).

## 7. Curate

Open `http://localhost:3000/admin/curation`, or ask the API directly:

```bash
curl -H "Authorization: Bearer $ADMIN_API_KEY" http://localhost:8000/admin/curation
```

Each study shows its datasets' QC status (`requires_curator_review` above the
missing-value threshold) and its ontology completeness. Correct the ontology
with `PATCH /admin/studies/{id}/ontology`; every change is in the audit log
(`GET /audit-logs`).

## 8. Export

```bash
curl -o first_dataset.zip http://localhost:8000/datasets/1/export
```

The archive holds the dataset's matrix and a `study_manifest.json` that can be
ingested again.

## 9. Deploy

Set `ENVIRONMENT=production` and an `ADMIN_API_KEY` of 32 characters or more
in `infra/.env`; the API refuses to start without them. Then deploy with Docker
Compose or without it, on SQLite or PostgreSQL, as [Deployment](deployment.md)
describes, including backups.
