# BioMedPlatform: A Queryable, Integrative Multi-Omics Database Enabling Cross-Study Dataset Discovery and Pattern Matching

---

## Abstract

Multi-omics research generates vast collections of studies and datasets that are stored in heterogeneous repositories with limited interoperability. Existing databases index metadata at the study level, but lack the ability to query across datasets by biological content, apply pattern matching within expression matrices, or aggregate structured summaries across independent studies. Here we present **BioMedPlatform**, an open, API-first integrative database for RNA-seq, post-translational modification (PTM), and time-series molecular data. BioMedPlatform organises data into a hierarchical model of studies, datasets, features, and samples, and exposes a global search layer that operates at the dataset level rather than the metadata level. Key capabilities include full-text search across all studies, field-scoped dataset-level pattern matching, JSONB ontology filtering, cross-study feature trajectory analysis, structured result summaries (Measurement Info, Matrix Info, Modality Distribution, Tissue Distribution), dataset versioning with full lineage tracking, and zero-compute browser-side matrix visualisation. The platform is publicly accessible via a REST API and an interactive web interface, and is designed to serve as a queryable, analysis-ready layer on top of multi-study multi-omics collections.

---

## 1. Introduction

The proliferation of high-throughput molecular profiling technologies has produced an enormous and rapidly growing corpus of publicly deposited omics datasets. Repositories such as the Gene Expression Omnibus (GEO), Proteomics Identifications Database (PRIDE), and the Short Read Archive (SRA) collectively archive hundreds of thousands of accessions, yet the discoverability and reusability of their content remain constrained by a common architectural limitation: search operates at the level of study metadata rather than biological content.

In practice, a researcher wishing to identify all datasets in which a specific gene or protein is measured under a given tissue or disease context must download raw data from multiple sources, normalise heterogeneous formats, and perform query operations locally. No existing public resource provides a unified, queryable layer that spans studies and permits content-level filtering. Cross-study integration—aggregating signal from independent experiments into a common analytical frame—requires significant manual effort and introduces reproducibility concerns.

Several specialised databases address subsets of this problem. ExpressionAtlas[^petryszak2016expression] provides curated re-analyses of RNA-seq datasets but does not support user-defined cross-study queries or time-series data. The Human Protein Atlas[^uhlen2015proteomics] offers tissue-level expression summaries but is limited to a single curated gene set and one organism. ProteomicsDB[^schmidt2018proteomicsdb] integrates mass-spectrometry data but does not support time-series experiments or RNA-seq. None of these resources exposes a programmatic interface enabling dataset-level pattern matching or returns aggregated structured summaries across a user-submitted query.

[^petryszak2016expression]: Petryszak, R. *et al.* Expression Atlas update—an integrated database of gene and protein expression in humans, animals and plants. **Nucleic Acids Research** 44(D1), D746–D752 (2016).
[^uhlen2015proteomics]: Uhlén, M. *et al.* Proteomics. Tissue-based map of the human proteome. **Science** 347(6220), 1260419 (2015).
[^schmidt2018proteomicsdb]: Schmidt, T. *et al.* ProteomicsDB. **Nucleic Acids Research** 46(D1), D1271–D1281 (2018).

The absence of an open, extensible, integrative platform that supports:

1. global dataset-level search across heterogeneous study collections;
2. pattern matching over feature names, sample attributes, and ontology terms simultaneously;
3. cross-study feature trajectory retrieval for time-series data; and
4. structured, machine-readable summaries of search results,

represents a significant gap in the data infrastructure of the life sciences.

BioMedPlatform was designed to fill this gap. It is not a repository in the conventional sense—it does not serve as a primary deposition archive. Instead, it is a **queryable, integrative, analysis-ready system** that ingests curated datasets, normalises their representation, and exposes them through a unified API that enables the query patterns described above. This paper describes the database structure, content, search architecture, system design, and use cases of BioMedPlatform.

---

## 2. Database Overview

### 2.1 Conceptual Model

BioMedPlatform organises biological knowledge into a six-layer hierarchy (Figure 1):

```
Study
 └── Dataset  (versioned; one or more per study)
      ├── Feature  (gene / transcript / protein / peptide / PTM site)
      ├── Sample   (with optional timepoint association)
      └── Measurement  (scalar value linking feature × sample × timepoint)
```

A **Study** is the top-level provenance unit. It corresponds to a published or unpublished investigation and carries bibliographic metadata, ontology annotations (organism, disease, tissue, cell type), and external accessions (GEO, SRA, PRIDE, ProteomeXchange).

A **Dataset** is a versioned, modality-specific data collection within a study. Each dataset carries its own modality tag (`rna_seq`, `ptm`, or `time_series`), quality-control metrics, and a version lineage chain. Multiple versions of the same dataset are supported through a linear succession model (`previous_version_id` foreign key); only the current non-archived version is returned by default.

**Features** represent named biological analytes. Feature types include: `gene`, `transcript`, `protein`, `peptide`, `ptm_site`, and `custom`. Type-specific attributes (gene symbol, chromosomal coordinates, protein accession, PTM site position) are stored in normalised extension tables (`gene_features`, `transcript_features`, `proteins`, `peptides`, `ptm_sites`).

**Samples** represent individual biological specimens associated with a dataset. Each sample carries a name, optional description, sample type, and an optional timepoint reference enabling time-series analysis.

**Measurements** are scalar quantitative observations linking a feature to a sample (and optionally a timepoint). Each measurement carries a numeric value, unit, and measurement type (e.g., `rna_tpm`, `rna_count`, `intensity`, `log2ratio`).

**Files** store references to raw and processed data files (matrix files, sample metadata files) associated with datasets.

### 2.2 Ontology Integration

Study-level ontology annotations are stored as a PostgreSQL JSONB column (`studies.ontology`) that preserves the ontology keys provided in the source manifests' `OntologyTerms` block (for example, `tissue_bto`, `disease_mondo`, `ncbi_taxon_id`, `mod_unimod`). A GIN index on this column enables sub-millisecond JSONB containment queries over these raw keys. During curation, ontology entries are resolved into a small set of canonical facets—`ncbi_taxon_id`, `disease`, `tissue`, and `cell_type`—which are used by the `/search` API for ontology filtering. Ontology completeness is scored as the fraction of these four biological-context facets that have at least one mapped term (0.0–1.0), providing curators with an actionable quality metric.

Structured ontology terms are additionally stored in a dedicated `ontology_terms` table, and entities (datasets, features, and samples) can be linked to ontology terms through an `annotations` junction table.

### 2.3 Provenance and Audit

Data modifications to core entities (`studies`, `datasets`, and `measurements`) are logged automatically via PostgreSQL triggers on those tables. The `audit_logs` table records the table name, record identifier, operation type (`INSERT`, `UPDATE`, `DELETE`), and the full old and new JSONB snapshots of the affected row. Soft-delete semantics are enforced via `is_deleted` flags, so deleted records remain queryable by administrators. Dataset versioning creates an immutable provenance trail: archiving a dataset version sets `is_archived = true`, and the new version references the old through `previous_version_id`. A unique partial index ensures at most one active successor per dataset version.

---

## 3. Database Content

BioMedPlatform stores data across three biological modalities:

**RNA-seq** datasets contain gene and transcript expression profiles. Features are stored with gene symbols, Ensembl identifiers, and chromosomal coordinates. Quantification values include raw count data and transcripts per million (TPM) normalised values stored in the generic `measurements` table, tagged by dataset modality and feature type.

**PTM** (post-translational modification) datasets contain protein, peptide, and PTM site-level quantification. Protein entries carry UniProt accessions; peptide entries store amino acid sequences and cleavage positions; PTM site entries record the modified amino acid position and modification type. Quantitative values include peptide intensities and log₂-transformed ratios stored in the generic `measurements` table, with PTM-specific metadata captured via associated feature and sample records.

**Time-series** datasets extend either of the above modalities with an explicit temporal dimension. Each timepoint is assigned a label, time value stored as a timestamp, and optional description. Measurements are linked to timepoints, enabling trajectory reconstruction across ordered biological states (e.g., cell differentiation, drug treatment time courses). Time-series datasets require specification of a `time_unit` field (e.g., hours, days, passages).

The database schema accommodates 20+ relational tables. In the current implementation, central quantitative data are stored in a single `measurements` table that is used by the ingest pipeline and queried by matrix and trajectory endpoints. Modality-specific extensions (`expression_measurements` for RNA-seq and `ptm_measurements` for PTM data) are defined in the schema as optional tables reserved for future or specialised pipelines and may not be populated in all deployments. This design supports efficient modality-specific queries without sacrificing schema integrity.

---

## 4. Design Principles

BioMedPlatform was constructed according to four guiding principles:

**Dataset-level searchability.** Traditional biological databases index study-level metadata. BioMedPlatform extends search into the dataset layer: queries can match on dataset name, modality, feature identifiers, and sample attributes simultaneously. When a search is executed, the response includes not only matching studies but also matching dataset records with feature and sample counts.

**Cross-study integration.** All datasets are stored in a single schema with a common entity model regardless of their source publication. Queries that return studies return the union of all matching studies; aggregated structured summaries (Modality Distribution, Tissue Distribution) span all matching records. The feature trajectory endpoint (`GET /features/trajectory`) retrieves the expression trajectory of a named feature across all public datasets in the database, grouped by study, enabling direct cross-study comparison of molecular dynamics.

**Normalisation of heterogeneous data.** Ingested datasets are harmonised to a common entity model through a validated manifest format (`study_manifest.json`). The manifest schema enforces required fields per modality (e.g., `time_unit` for `time_series`; external accessions for `rna_seq` and `ptm`), reducing ingestion-time inconsistencies. All quantitative values are stored with explicit units and measurement types.

**FAIR principles.** Each dataset is assigned stable database identifiers. Ontology annotations are provided through controlled fields linked to standard biological ontologies (NCBI Taxonomy, disease and tissue ontologies). Public API endpoints are versioned and documented through auto-generated OpenAPI (Swagger) and ReDoc interfaces. Datasets can be exported as self-describing ZIP archives containing a `study_manifest.json` and a labelled matrix CSV.

**Extensibility.** The schema is designed to accommodate new modalities. The `feature_type` constraint, modality constraint, and measurement extension tables can be expanded without altering the core entity structure. The admin curation interface enables iterative ontology annotation by curators after initial ingest.

---

## 5. Search System

The search system is the central analytical contribution of BioMedPlatform. It enables queries that span the full depth of the data hierarchy, from study-level text to dataset-level content and ontology-level structure.

### 5.1 Global Full-Text Search

The primary search endpoint (`GET /search`) executes a full-text query across the following fields simultaneously:

- Study name and description (indexed as a PostgreSQL `tsvector` with a GIN index and automatically maintained by a trigger)
- Dataset name, description, and modality
- Feature names within datasets
- Sample names within datasets
- Study ontology term values (stored in the `studies.ontology` JSONB column)

On PostgreSQL, queries are processed through `plainto_tsquery`, which handles phrase normalisation, stop-word removal, and stemming. On SQLite (used in tests), a case-insensitive ILIKE fallback is applied. This architecture ensures semantic portability while maintaining high performance in production.

### 5.2 Field-Scoped Pattern Matching

Callers may restrict search scope using the `fields` query parameter, accepting a comma-separated list of field names: `study`, `description`, `dataset`, `modality`, `features`, `samples`. Setting `fields=features` confines the query exclusively to feature-name matching within datasets. This enables targeted dataset discovery: a researcher querying for a specific gene symbol can retrieve precisely the datasets that contain measurements for that analyte, without false positives from incidental mentions in free-text descriptions.

### 5.3 Ontology Filtering

Arbitrary key-value filters supplied as extra query parameters (e.g., `?ncbi_taxon_id=9606&tissue=lung`) are applied as JSONB containment operations against the `studies.ontology` column. Multiple filters are combined with AND semantics. Key names are validated against a strict regular expression (`^[A-Za-z_][A-Za-z0-9_]*$`) to prevent path-injection attacks. This mechanism enables faceted search without requiring a separate faceted search index.

### 5.4 Structured Result Summaries

Every response from `GET /search` includes structured aggregated summaries across all matching records:

| Summary Field | Description |
|---|---|
| `measurement_info` | Dataset-level measurement summary: `total_datasets`, `modality_counts`, and `measurement_types` (counts by `measurement_type`) |
| `matrix_info` | Dataset/accession summary: `datasets_with_accessions`, `accession_sources`, and `modalities_present` |
| `modality_distribution` | Count of datasets per modality (`rna_seq`, `ptm`, `time_series`) |
| `tissue_distribution` | Count of studies per tissue ontology term |

These summaries are returned inline with the primary result set. This design allows a single API call to provide both a list of matching studies and a data landscape summary—information that might otherwise require multiple queries and client-side aggregation.

### 5.5 Autocomplete

The `GET /search/autocomplete` endpoint returns prefix-matched suggestions combining feature names (biological analyte identifiers) and ontology terms (disease and organism names). This endpoint is wired to the frontend search input to guide queries toward biologically meaningful terms.

### 5.6 Cross-Study Feature Trajectories

The `GET /features/trajectory` endpoint retrieves the complete expression trajectory of a named feature across all public datasets in the database. The response is structured as a three-level hierarchy: `FeatureTrajectoryResponse` → `StudyTrajectory[]` → `DatasetTrajectory[]` → `TimepointTrajectory[]`. Each timepoint entry includes the mean expression value, a control-normalised value, and the full vector of per-sample values. This endpoint is the primary mechanism for cross-study integrative analysis: researchers can retrieve the global expression history of a target analyte in a single request.

### 5.7 Comparison with Traditional Approaches

Traditional biological databases return flat lists of study metadata records matching a keyword. Pattern matching against data content requires downloading and locally processing each dataset. BioMedPlatform inverts this model: the search layer queries against ingested content and returns dataset-level matches with pre-computed aggregates. The distinction is analogous to the difference between querying a full-text search engine and querying a document repository by filename: BioMedPlatform enables the former at the biological dataset granularity.

---

## 6. Data Processing

### 6.1 Ingest Pipeline

Data is ingested through a command-line script (`apps/api/scripts/ingest_study.py`) that reads a study directory containing a `study_manifest.json` file. The manifest is validated by a Pydantic schema (`manifest_schema.py`) that enforces:

- Required top-level fields: `study_name`, `file_resources`, `datasets`, `ontology`
- Modality-specific requirements at the dataset level: each dataset declares its `modality` (`rna_seq`, `ptm`, or `time_series`), with `time_unit` required for `time_series`; `accessions` with GEO/SRA entries required for `rna_seq`; and `accessions` with PRIDE/ProteomeXchange entries required for `ptm`
- Feature type coherence: feature entries must carry modality-appropriate attributes

Validated records are written directly to the database using SQLAlchemy async sessions. File resources declared in the manifest are registered as `File` rows; the matrix file and optional sample metadata file are additionally linked to their parent dataset.

### 6.2 Normalisation

Quantitative data is stored with explicit `unit` and `measurement_type` fields in the generic `measurements` table. TPM values and raw counts are distinguished by `measurement_type` tags rather than stored in separate tables. This normalisation ensures that downstream queries can filter on measurement semantics, not just numeric values.

### 6.3 Harmonisation

Cross-study harmonisation is achieved through the shared controlled vocabulary. Feature names are stored with case-insensitive lookup supported by a functional index on `lower(features.name)`. Ontology annotations are curated post-ingest through the admin curation interface, which provides completeness scores and batch-editing capabilities. Datasets with missing ontology fields are flagged with status `requires_curator_review`.

### 6.4 Validation and Quality Control

Datasets are assigned a `status` field constrained to `NULL` (pending review), `'ok'` (validated), or `'requires_curator_review'` (flagged). Dataset QC metrics are stored as a JSONB blob (`dataset_qc_metrics`) allowing modality-specific quality fields without schema migration. The curation dashboard surfaces ontology completeness scores and QC status for all active datasets, enabling systematic data quality monitoring.

---

## 7. System Architecture

BioMedPlatform is deployed as a three-tier web application:

### 7.1 Backend

The API layer is implemented in **FastAPI** (Python 3.11), using an async-first execution model with SQLAlchemy 2.x async sessions backed by `asyncpg` on PostgreSQL. All database-facing operations are non-blocking. The Pydantic v2 schema layer enforces strict type contracts between the ORM models and external API consumers. Admin endpoints are protected by an `ADMIN_API_KEY` bearer token checked by a FastAPI dependency.

### 7.2 Database

The persistence layer is **PostgreSQL** with a schema defined in `packages/db/schema.sql`. PostgreSQL-specific features used include:

- **TSVECTOR** and **GIN index** for sub-millisecond full-text search
- **JSONB** and GIN index for ontology faceted filtering
- **PL/pgSQL triggers** for automatic `tsvector` maintenance and audit log population
- **Partial unique index** on `datasets.previous_version_id` to enforce version lineage integrity

A custom SQLAlchemy dialect shim (`_JSONB`, `_TSVECTOR`, `_PK_TYPE` types) maps PostgreSQL-specific types to SQLite equivalents for test portability.

### 7.3 Frontend

The web interface is implemented in **Next.js 14** (TypeScript), backed by a shared `packages/ui` component library. Notable frontend subsystems:

- **HeatmapCanvas**: Renders expression matrices on a single `<canvas>` element with virtual scrolling (ghost-spacer + sticky canvas pattern) and progressive 500-feature page loading via the matrix-proxy API. No server-side rendering of plot data is required.
- **DatasetDistributionView**: Plotly.js box-and-whisker plots loaded via dynamic import (SSR disabled) for per-sample distribution visualisation, supporting grouping by timepoint or sample type.
- **CurationDashboard**: React Query v4 + TanStack Table v8 with optimistic PATCH updates for ontology curation.
- **RecordTabs**: Lazy tab mounting (only the active tab is rendered) to minimise unnecessary data fetches.

The Next.js app proxies selected routes to FastAPI (e.g., `/api/files/[id]`, `/api/search`, `/api/features/trajectory`, `/api/matrix-proxy`) to simplify CORS handling and enable server-side authentication enforcement.

### 7.4 API

The public REST API is fully documented through auto-generated OpenAPI (accessible at `/docs`) and ReDoc (at `/redoc`) interfaces. Key endpoint groups:

| Group | Endpoints | Notes |
|---|---|---|
| Studies | `GET /studies`, `DELETE /studies/{id}` | Cursor-paginated; soft-delete |
| Datasets | `GET /datasets`, `GET /datasets/{id}`, `POST /datasets/{id}/new-version`, `DELETE /datasets/{id}` | Version-aware; archive-aware |
| Matrix | `GET /datasets/{id}/matrix` | Sparse matrix, paginated by features |
| Export | `GET /datasets/{id}/export` | ZIP: manifest + labelled matrix CSV |
| Search | `GET /search`, `POST /search`, `GET /search/autocomplete` | Full-text + JSONB + field scoping |
| Trajectory | `GET /features/trajectory` | Cross-study normalised expression |
| Admin | `GET /admin/curation`, `PATCH /admin/studies/{id}/ontology` | Bearer-token protected |
| Audit | `GET /audit-logs` | Immutable change history |

### 7.5 Deployment

The full stack is containerised using Docker Compose (`infra/docker-compose.yml`). PostgreSQL, FastAPI, and Next.js run as separate services. The schema is applied from `packages/db/schema.sql` at container start. Documentation is deployed to GitHub Pages via a CI workflow triggered on pushes to `main`.

---

## 8. Use Cases

### 8.1 Cross-Study Gene Expression Query

A researcher investigating the expression dynamics of a transcription factor across multiple differentiation studies submits a query to `GET /features/trajectory?feature_name=MYC`. The API returns a `FeatureTrajectoryResponse` enumerating every public dataset that contains a feature named `MYC`, grouped by study, with per-timepoint mean and normalised expression values. No download or local processing is required. The returned data can be directly plotted to compare MYC dynamics across independent experimental contexts.

### 8.2 Dataset Discovery by Tissue and Modality

A researcher seeking RNA-seq datasets from human lung tissue submits `GET /search?q=lung&ncbi_taxon_id=9606&fields=study,dataset`. The API applies the full-text query against study and dataset fields and additionally constrains results to studies with `ncbi_taxon_id: 9606` in the ontology JSONB. The response `modality_distribution` field reveals the breakdown of matching datasets by modality, and `tissue_distribution` confirms the tissue ontology terms represented. This structured summary allows rapid landscape assessment without iterating over individual records.

### 8.3 Aggregation Across PTM Studies

A proteomics team integrating phosphorylation data across multiple cell-line experiments queries `GET /search?q=phospho&fields=features,modality`. The response `measurement_info` field returns the total number of PTM measurements matching the query, and `matrix_info` provides the aggregate feature and sample counts. This enables data volume estimation prior to any data download or local analysis pipeline invocation.

### 8.4 Dataset Version Management

A curator updating a dataset with corrected normalisation values creates a new dataset version via `POST /datasets/{id}/new-version`. The previous version is automatically archived (`is_archived = true`) and its `id` is stored as `previous_version_id` on the new version. The full version lineage is retrievable through `GET /datasets/{id}/versions`. Downstream consumers unaware of the version update continue to receive the current non-archived version by default.

### 8.5 Matrix Visualisation

A user viewing a specific dataset in the web interface triggers the `HeatmapCanvas` component, which progressively loads feature blocks of 500 from the paginated `GET /datasets/{id}/matrix` endpoint and renders them directly onto a `<canvas>` element with virtual scrolling. Box-and-whisker plots of per-sample distributions are rendered client-side by Plotly.js. No server-side plot generation or data transformation is required, enabling large matrix visualisation on commodity hardware.

---

## 9. Data Quality

### 9.1 Validation at Ingest

The ingest pipeline validates all manifest fields through a Pydantic schema before any database write is attempted. Validation enforces:

- Modality-specific required fields (e.g., `time_unit` for `time_series` datasets)
- Accession coherence by modality (GEO/SRA for RNA-seq; PRIDE/ProteomeXchange for PTM)
- Feature type compatibility with the declared modality
- Non-empty identifiers for all named entities

### 9.2 Post-Ingest Curation

After ingest, datasets enter a curation workflow managed through the admin interface. Datasets receive a `status` of `NULL` (unchecked) or `'requires_curator_review'` (flagged) based on automatic checks. Curators access the curation dashboard (`GET /admin/curation`) which displays all active datasets with their QC status, ontology completeness scores, and version information. Ontology fields can be updated via `PATCH /admin/studies/{id}/ontology`, and scores are recalculated on update.

### 9.3 Consistency Checks

The database enforces referential integrity through foreign key constraints across all tables. The unique partial index on `datasets.previous_version_id` prevents bifurcation of version lineage. Soft-delete semantics ensure deleted records do not disappear from the audit trail. The `audit_logs` triggers capture both old and new state for every row modification, enabling post-hoc consistency auditing.

---

## 10. Discussion

### 10.1 Comparison with Existing Databases

BioMedPlatform differs from existing resources in the scope and depth of its query capability. ExpressionAtlas provides re-analysed RNA-seq results from a curated gene set but does not support user-submitted cross-study feature trajectory queries or PTM data. PRIDE supports proteomics deposition and search but does not integrate RNA-seq or time-series data or expose dataset-level content queries. GEO supports study-level metadata search but does not permit queries against feature-level data content without downloading raw files. ProteomicsDB integrates mass-spectrometry data across human tissues but does not support cross-study trajectory analysis or time-series experiments.

The primary architectural distinction of BioMedPlatform is the **dataset-level search layer**: queries match against ingested biological content (feature names, sample attributes, measurement types) rather than only against study metadata. This is implemented as a unified PostgreSQL query that combines full-text search, JSONB ontology filtering, and relational joins across the study–dataset–feature hierarchy in a single request.

### 10.2 Advantages

- **Single API call for cross-study summaries**: The structured summary fields returned by `GET /search` eliminate the need for multiple round-trips and client-side aggregation.
- **Time-series integration**: First-class support for temporally ordered experiments with control-normalised trajectory retrieval is not available in any existing public database for multi-omics data.
- **Versioned, provenance-tracked data**: Full audit logs and dataset versioning with lineage chains provide a level of reproducibility traceability beyond most public repositories.
- **Zero-compute visualisation**: Client-side matrix rendering removes server-side bottlenecks for large dataset exploration.

### 10.3 Limitations

The current implementation ingests data through a structured manifest format, which requires upfront data preparation by depositors. Support for direct upload of standard file formats (e.g., GEO SOFT, PRIDE XML, AnnData HDF5) via the API is not yet available. The full-text search is currently limited to pre-tokenised fields stored in the tsvector column; semantic similarity search or embedding-based retrieval is not implemented. The cross-study trajectory endpoint currently retrieves exact feature name matches; fuzzy matching and synonym resolution via ontology graphs remain future work.

---

## 11. Conclusion

BioMedPlatform provides a queryable, integrative, analysis-ready database for multi-omics biological datasets. By extending search from the study-metadata level to the dataset-content level and providing structured result summaries, cross-study feature trajectories, and versioned provenance tracking, BioMedPlatform enables a class of analytical queries that cannot be addressed by existing deposition repositories. The platform is designed for extensibility: new modalities, ontology sources, and query types can be added without disrupting the core schema or API contract.

---

## 12. Future Work

Planned extensions to BioMedPlatform include:

- **Direct format ingest**: Support for GEO SOFT matrix tables, PRIDE XML exports, and AnnData/HDF5 files, reducing the data preparation burden for depositors.
- **Semantic feature matching**: Integration of gene and protein synonym databases to resolve equivalent analyte identifiers across studies that use different naming conventions.
- **Embedding-based search**: Dense vector representations of study descriptions and feature sets to enable similarity-based dataset retrieval.
- **Graph-based ontology traversal**: Hierarchical ontology queries (e.g., all tissues within the anatomical region "respiratory tract") using OBO Foundry ontology graphs.
- **Differential expression modules**: Server-side computation of differential expression statistics across user-defined sample groups within or across datasets.
- **Multi-species trajectory alignment**: Ortholog-mapped cross-species expression trajectories for comparative biology.
- **Federated query support**: A SPARQL-compatible or GA4GH DRS-compatible interface to enable federated queries against remote BioMedPlatform instances.

---

## Availability

BioMedPlatform source code is available at [https://github.com/bibymaths/platform-dev](https://github.com/bibymaths/platform-dev) under an open-source licence. Full API documentation is available at the `/docs` and `/redoc` endpoints of a deployed instance. Documentation is published at [https://bibymaths.github.io/platform-dev/](https://bibymaths.github.io/platform-dev/). Deployment requires Docker Compose; a complete getting-started guide is provided in the platform documentation.

---

## Acknowledgements

The authors thank contributors to the FastAPI, SQLAlchemy, Next.js, Pydantic, and Plotly.js projects, without which the platform could not have been constructed in its current form.
