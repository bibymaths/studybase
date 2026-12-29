# API Reference

This page covers two complementary ways to explore the Studybase API:

1. **Auto-generated docstring reference** — Python classes and their fields, rendered directly from the source code via `mkdocstrings`.
2. **Interactive OpenAPI UI** — Live Swagger UI / ReDoc powered by the FastAPI `openapi.json` spec.

---

## Python Module Reference

### `apps/api/schemas.py` — Pydantic Schemas

These Pydantic models define the *external* API contract (request bodies and response payloads). They are intentionally decoupled from the SQLAlchemy ORM models so the persistence layer can evolve independently.

::: schemas.AuditLog

::: schemas.Study

::: schemas.StudySummary

::: schemas.Dataset

::: schemas.DatasetDetail

::: schemas.Timepoint

::: schemas.Sample

::: schemas.Feature

::: schemas.Measurement

::: schemas.MatrixResponse

::: schemas.TimepointTrajectory

::: schemas.TrajectoryNormalization

::: schemas.DatasetTrajectory

::: schemas.StudyTrajectory

::: schemas.FeatureTrajectoryResponse

::: schemas.StudyCurationRow

::: schemas.OntologyUpdateRequest

::: schemas.OntologyUpdateResponse

---

### `apps/api/models.py` — SQLAlchemy ORM Models

These classes are the schema; the Alembic migrations build it and `packages/db/schema.sql` is generated from them.

::: models.AuditLog

::: models.Study

::: models.Dataset

::: models.Timepoint

::: models.Sample

::: models.Feature

::: models.Measurement

::: models.File

::: packs.rnaseq.models.GeneFeature

::: packs.rnaseq.models.ExpressionMeasurement

::: packs.ptm.models.Protein

::: packs.ptm.models.Peptide

::: packs.ptm.models.PtmSite

::: packs.ptm.models.PtmMeasurement

---

## Interactive OpenAPI Specification

### Accessing the live docs

When the FastAPI server is running, the interactive documentation is available at:

| URL | Interface |
|---|---|
| `http://localhost:8000/docs` | **Swagger UI** — try endpoints directly in the browser |
| `http://localhost:8000/redoc` | **ReDoc** — clean, three-panel reference layout |
| `http://localhost:8000/openapi.json` | Raw OpenAPI 3.x JSON spec |

### Exporting `openapi.json`

To generate a static copy of the spec (e.g., for CI validation or embedding in this docs site):

```bash
# Start the API server from the apps/api directory
cd apps/api && uvicorn main:app --host 0.0.0.0 --port 8000 &

# Download the spec
curl -s http://localhost:8000/openapi.json -o docs/openapi.json
```

Or, without running a server, export programmatically:

```python
import json
import sys

sys.path.insert(0, "apps/api")
from main import app

with open("docs/openapi.json", "w") as f:
    json.dump(app.openapi(), f, indent=2)
```

### Embedding Swagger UI in the docs site

Add the following HTML block to any Markdown page to render an interactive Swagger UI panel directly inside the documentation site:

```html
<!-- docs/openapi-ui.md -->
# Live API Explorer

<div id="swagger-ui"></div>

<link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist/swagger-ui.css" />
<script src="https://unpkg.com/swagger-ui-dist/swagger-ui-bundle.js"></script>
<script>
  SwaggerUIBundle({
    url: "openapi.json",
    dom_id: "#swagger-ui",
    presets: [SwaggerUIBundle.presets.apis, SwaggerUIBundle.SwaggerUIStandalonePreset],
    layout: "BaseLayout"
  });
</script>
```

> **Note:** Place `openapi.json` in the `docs/` directory so Zensical copies it to the built site automatically. The `url: "openapi.json"` setting in the examples above will then load that file from the generated site.

### Embedding ReDoc in the docs site

```html
<!-- docs/redoc.md -->
# API Reference (ReDoc)

<div id="redoc-container"></div>

<script src="https://cdn.jsdelivr.net/npm/redoc/bundles/redoc.standalone.js"></script>
<script>
  Redoc.init("openapi.json", {}, document.getElementById("redoc-container"));
</script>
```

---

## Key Endpoints at a Glance

| Method | Path | Description |
|---|---|---|
| `GET` | `/studies` | List all non-deleted studies |
| `GET` | `/search` | Full-text + ontology search over studies |
| `GET` | `/studies/{id}` | Get a single study |
| `GET` | `/datasets` | List datasets (filters: `version_tag`, `include_archived`) |
| `GET` | `/datasets/{id}` | Get dataset detail including QC metrics |
| `POST` | `/datasets/{id}/new-version` | Create a new dataset version (archives previous) |
| `GET` | `/datasets/{id}/matrix` | Paginated expression matrix (feature-major order) |
| `GET` | `/features/trajectory` | Cross-study trajectory of a feature, normalized to a baseline (see below) |
| `GET` | `/packs` | Data-type packs switched on |
| `POST` | `/auth/login` | Log in: returns a bearer token |
| `GET` | `/auth/me` | The logged-in user and role |
| `GET`, `POST`, `PATCH` | `/admin/users` | Users (admin, `AUTH_MODE=jwt`) |
| `GET` | `/manifest/schema` | Study manifest as JSON Schema |
| `GET` | `/admin/curation` | Curator dashboard — studies + datasets + ontology scores |
| `PATCH` | `/admin/studies/{id}/ontology` | Update a study's ontology JSONB |
| `GET` | `/audit-logs` | Paginated audit log |

### Trajectory normalization

`GET /features/trajectory?feature_name=TP53` averages the feature over the
samples of each timepoint (`mean_value`) and compares each mean with a
baseline (`normalized_value`):

| Parameter | Values | Default |
|---|---|---|
| `baseline` | `first_timepoint`, `none`, or a timepoint label (a named condition, e.g. `ctrl`) | `first_timepoint` |
| `scale` | `linear`: `mean / baseline`; `log` (values already on a log scale, e.g. log2 fold change): `mean - baseline` | the scale the measurement type's pack declares (e.g. `rna_tpm` linear, `rna_log2_fold_change` log), else `linear` |

Each dataset carries a `normalization` object: `baseline`, `scale`, `source`
(`query`, `pack` or `default`), `baseline_timepoint_id`, and `reason`. When
the baseline is missing, has no values, or is zero on a linear scale,
`normalized_value` is `null` and `reason` says why; it is never set to zero.

!!! info "Who may call what"
    Reads are public. Writes need a login: `POST /auth/login` with `{"username", "password"}` returns a bearer token (`Authorization: Bearer <token>`). The **curator** role (or higher) is needed for `POST /datasets/{id}/new-version`, `PATCH /admin/studies/{id}/ontology`, `GET /admin/curation` and `GET /audit-logs`; the **admin** role for the three `DELETE` endpoints and `/admin/users`. No token: `401`; an expired one: `401`; an invalid one, or too low a role: `403`. `ADMIN_API_KEY` works as an admin token in every mode. Each write adds an `audit_logs` row naming the user. See [Deployment](deployment.md#authentication).
