# BioMedPlatform: A Manifest-Driven Standardization and Normalization Layer for Analysis-Ready Multi-Omics Time-Series Data

---

## Abstract

Publicly deposited omics data—RNA-seq count tables, mass-spectrometry intensities, post-translational modification (PTM) quantifications—is not analysis-ready. Raw outputs arrive in instrument- and pipeline-specific formats (MaxQuant evidence files, chromatogram peak lists, heterogeneous count matrices), metadata is inconsistent or absent, and no unified study manifest links samples, features, and measurements across modalities. Computational modeling workflows (ODE/PDE systems, machine-learning and deep-learning pipelines) require clean, structured, harmonized datasets with aligned feature–sample–measurement schemas and controlled metadata, yet researchers must perform ad-hoc reformatting and integration before any model can be trained or fitted.

Here we present **BioMedPlatform**, an open standardization, normalization, and digitization layer for multi-omics time-series data spanning RNA-seq, PTM, and temporal molecular profiling. BioMedPlatform enforces a manifest-driven ingestion pipeline that validates modality-specific constraints, normalizes quantitative values with explicit units and measurement types, integrates ontology-controlled metadata (organism, disease, tissue, cell type), and produces a unified feature–sample–measurement schema across all ingested studies. The output is a set of analysis-ready datasets suitable for direct consumption by downstream modeling frameworks.

Secondary capabilities—full-text search, cross-study feature trajectory retrieval, dataset versioning, and browser-based matrix visualization—are built on top of this standardized data layer.

---

## 1. Introduction

The proliferation of high-throughput molecular profiling technologies has produced an enormous corpus of publicly deposited omics data. Repositories such as the Gene Expression Omnibus (GEO), Proteomics Identifications Database (PRIDE), and the Short Read Archive (SRA) collectively archive hundreds of thousands of accessions. However, the data in these repositories is not analysis-ready. Raw outputs arrive in heterogeneous, instrument-specific formats: MaxQuant evidence tables, chromatogram peak lists, SOFT matrix files, and ad-hoc count tables with inconsistent column layouts. Metadata—organism, tissue, disease context, time points—is frequently incomplete, unstandardized, or absent entirely. No unified study manifest ties together the samples, features, and measurements within or across modalities.

This lack of standardization is a bottleneck for computational modeling. ODE and PDE systems describing gene regulatory networks, machine-learning classifiers for disease state prediction, and deep-learning architectures for temporal expression forecasting all share a common prerequisite: clean, structured, harmonized input data with explicit feature identifiers, aligned sample annotations, controlled metadata, and consistent quantitative units. Consider a researcher attempting to model the interplay between transcriptional regulation and phosphorylation dynamics in a disease time course. This task requires locating relevant RNA-seq, protein, and PTM datasets, then manually reformatting each into a common schema, reconciling feature naming conventions, imputing or standardizing missing metadata, and aligning temporal axes—all before any modeling work can begin.

Several existing resources address fragments of this problem. Expression Atlas[^petryszak2016expression] provides curated re-analyses of RNA-seq data but does not harmonize across user-submitted studies or support PTM or time-series modalities. The Human Protein Atlas[^uhlen2015proteomics] offers tissue-level protein expression maps but is restricted to a single curated gene set and organism. ProteomicsDB[^schmidt2018proteomicsdb] integrates mass-spectrometry data but does not support RNA-seq, time-series experiments, or cross-modality alignment. None of these resources provides a manifest-driven ingestion system that enforces structural and metadata consistency at the point of entry, nor do they produce a unified feature–sample–measurement schema spanning RNA, protein, and PTM data.

[^petryszak2016expression]: Petryszak, R. *et al.* Expression Atlas update—an integrated database of gene and protein expression in humans, animals and plants. **Nucleic Acids Research** 44(D1), D746–D752 (2016).
[^uhlen2015proteomics]: Uhlén, M. *et al.* Proteomics. Tissue-based map of the human proteome. **Science** 347(6220), 1260419 (2015).
[^schmidt2018proteomicsdb]: Schmidt, T. *et al.* ProteomicsDB. **Nucleic Acids Research** 46(D1), D1271–D1281 (2018).

The core gap is the absence of a **standardization and normalization layer** that:

1. enforces a validated manifest schema at ingestion, ensuring structural consistency across heterogeneous source formats;
2. normalizes quantitative values with explicit units and measurement types across modalities;
3. integrates ontology-controlled metadata (organism, disease, tissue, cell type) into every study record; and
4. produces a unified feature–sample–measurement schema suitable for direct consumption by computational modeling pipelines.

BioMedPlatform was designed to fill this gap. It is not a primary deposition archive and it is not primarily a search engine. It is a **manifest-driven standardization, normalization, and digitization layer** that ingests multi-omics time-series data, enforces structural and metadata constraints, and produces analysis-ready datasets in a unified relational schema. Secondary capabilities—search, visualization, and API access—are built on top of this standardized data foundation. This paper describes the data model, ingestion pipeline, normalization strategy, system architecture, and modeling-oriented use cases of BioMedPlatform.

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

**Features** represent named biological analytes. Feature types include: `gene`, `transcript`, `protein`, `peptide`, `ptm_site`, and `custom`. Type-specific attributes (gene symbol, chromosomal coordinates, protein accession, PTM site position) are stored in normalized extension tables (`gene_features`, `transcript_features`, `proteins`, `peptides`, `ptm_sites`).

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

**RNA-seq** datasets contain gene and transcript expression profiles. Features are stored with gene symbols, Ensembl identifiers, and chromosomal coordinates. Quantification values include raw count data and transcripts per million (TPM) normalized values stored in the generic `measurements` table, tagged by dataset modality and feature type.

**PTM** (post-translational modification) datasets contain protein, peptide, and PTM site-level quantification. Protein entries carry UniProt accessions; peptide entries store amino acid sequences and cleavage positions; PTM site entries record the modified amino acid position and modification type. Quantitative values include peptide intensities and log₂-transformed ratios stored in the generic `measurements` table, with PTM-specific metadata captured via associated feature and sample records.

**Time-series** datasets extend either of the above modalities with an explicit temporal dimension. Each timepoint is assigned a label, time value stored as a timestamp, and optional description. Measurements are linked to timepoints, enabling trajectory reconstruction across ordered biological states (e.g., cell differentiation, drug treatment time courses). Time-series datasets require specification of a `time_unit` field (e.g., hours, days, passages).

The database schema accommodates 20+ relational tables. In the current implementation, central quantitative data are stored in a single `measurements` table that is used by the ingest pipeline and queried by matrix and trajectory endpoints. Modality-specific extensions (`expression_measurements` for RNA-seq and `ptm_measurements` for PTM data) are defined in the schema as optional tables reserved for future or specialised pipelines and may not be populated in all deployments. This design supports efficient modality-specific queries without sacrificing schema integrity.

---

## 4. Design Principles

BioMedPlatform was constructed according to five guiding principles:

**Manifest-driven standardization.** All data enters the platform through a validated manifest (`study_manifest.json`) that enforces structural consistency at the point of ingestion. The manifest schema requires modality-specific fields (e.g., `time_unit` for `time_series`; accessions for `rna_seq` and `ptm`), ensuring that every ingested dataset conforms to a predictable structure before any database write occurs. This eliminates the heterogeneity that makes raw public data unusable by modeling pipelines.

**Normalization with explicit semantics.** Quantitative values are stored with explicit `unit` and `measurement_type` tags (e.g., `measurement_type` values such as `rna_tpm`, `rna_count`, or `ptm`, combined with units like `count`, `tpm`, or `intensity` for PTM data). TPM values, raw counts, and PTM intensities are distinguished by measurement semantics rather than stored in separate, modality-specific tables; PTM `log2ratio` values, when present, are captured in a dedicated `log2ratio` column in `ptm_measurements` rather than as a `measurement_type`. This normalization ensures that downstream consumers—whether ODE solvers, ML pipelines, or visualization tools—can filter and interpret measurements unambiguously.

**Unified feature–sample–measurement schema.** All datasets, regardless of modality (RNA-seq, PTM, time-series), are represented in a single relational schema with a common entity model: Study → Dataset → Feature × Sample → Measurement. This cross-modality alignment is the prerequisite for any integrative modeling task that combines, for example, transcriptomic and phosphoproteomic data from the same biological system.

**Ontology-integrated metadata.** Study-level ontology annotations (organism, disease, tissue, cell type) are stored as structured JSONB and curated post-ingest against controlled vocabularies. Ontology completeness is scored as the fraction of four canonical biological-context facets that have at least one mapped term, providing an actionable quality metric. This ensures that every analysis-ready dataset carries machine-readable biological context.

**Extensibility.** The schema accommodates new modalities without altering the core entity structure. The `feature_type` constraint, modality constraint, and measurement extension tables can be expanded independently. The admin curation interface enables iterative ontology refinement after initial ingest.

Secondary capabilities—dataset-level search, cross-study feature trajectory retrieval, structured result summaries, and browser-based visualization—are built on top of this standardized data foundation rather than being primary design goals.

---

## 5. Search and Discovery

Because BioMedPlatform standardizes all ingested data into a unified relational schema with ontology-controlled metadata, it becomes possible to build a search layer that operates at the dataset-content level rather than the study-metadata level. The search system described below is a secondary capability enabled by the underlying standardization; it is not the platform's primary contribution.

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

The `GET /features/trajectory` endpoint retrieves the complete expression trajectory of a named feature across all public datasets in the database. The response is structured as a three-level hierarchy: `FeatureTrajectoryResponse` → `StudyTrajectory[]` → `DatasetTrajectory[]` → `TimepointTrajectory[]`. Each timepoint entry includes the mean expression value, a control-normalized value, and the full vector of per-sample values. This endpoint is the primary mechanism for cross-study integrative analysis: researchers can retrieve the global expression history of a target analyte in a single request.

### 5.7 Relationship to the Standardization Layer

The search and discovery capabilities described above are a direct consequence of the platform's standardization work. Because all datasets share a common feature–sample–measurement schema with ontology-controlled metadata, content-level queries become a straightforward relational operation rather than an ad-hoc integration task. Traditional biological databases return flat lists of study metadata matching a keyword; retrieving content-level matches requires downloading and locally processing each dataset. BioMedPlatform's standardized schema eliminates this step, but the search layer itself is a secondary benefit—not the platform's primary purpose.

---

## 6. Data Processing

The ingestion and normalization pipeline is the core contribution of BioMedPlatform. It transforms heterogeneous source data into a unified, analysis-ready schema.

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
| Trajectory | `GET /features/trajectory` | Cross-study normalized expression |
| Admin | `GET /admin/curation`, `PATCH /admin/studies/{id}/ontology` | Bearer-token protected |
| Audit | `GET /audit-logs` | Immutable change history |

### 7.5 Deployment

The full stack is containerised using Docker Compose (`infra/docker-compose.yml`). PostgreSQL, FastAPI, and Next.js run as separate services. The schema is applied from `packages/db/schema.sql` at container start. Documentation is deployed to GitHub Pages via a CI workflow triggered on pushes to `main`.

---

## 8. Use Cases

### 8.1 Preparing Multi-Modal Input for ODE/PDE Modeling

A systems biologist building an ODE model of NF-κB signaling requires aligned RNA-seq expression profiles and phosphorylation time courses from the same disease context. Without BioMedPlatform, this requires:

- downloading raw data from GEO and PRIDE separately,
- reformatting MaxQuant outputs and count tables into a common layout,
- reconciling gene/protein naming conventions,
- imputing missing metadata, and
- aligning temporal axes manually.

With BioMedPlatform, both RNA-seq and PTM datasets from relevant studies are already ingested into the unified feature–sample–measurement schema with standardized timepoints, explicit measurement types, and ontology-controlled metadata. The researcher exports the relevant datasets as labeled matrix CSVs and feeds them directly into the ODE solver without ad-hoc preprocessing.

### 8.2 Constructing Training Sets for Deep-Learning Temporal Models

A machine-learning team training a recurrent neural network to predict gene expression trajectories in cancer progression needs time-series RNA-seq datasets across multiple studies with consistent feature identifiers, sample annotations, and temporal metadata. BioMedPlatform's manifest-driven ingestion ensures that all time-series datasets carry a validated `time_unit`, ordered timepoint labels, and standardized feature names. The `GET /features/trajectory` endpoint retrieves the expression trajectory of a target gene across all public datasets, grouped by study, with per-timepoint mean and control-normalized values—structured output that maps directly to training input tensors without intermediate reformatting.

### 8.3 Cross-Study Integration for Meta-Analysis

A researcher conducting a meta-analysis of phosphorylation dynamics across multiple cell-line experiments queries the platform for PTM datasets matching a specific organism and tissue context. Because all datasets share the same feature–sample–measurement schema and carry ontology-controlled metadata, the researcher can aggregate measurements across studies without reconciling heterogeneous column layouts, inconsistent feature naming, or missing metadata fields. The standardized output supports direct input to statistical meta-analysis frameworks.

### 8.4 Dataset Version Management

A curator updating a dataset with corrected normalisation values creates a new dataset version via `POST /datasets/{id}/new-version`. The previous version is automatically archived (`is_archived = true`) and its `id` is stored as `previous_version_id` on the new version. The full version lineage is retrievable through `GET /datasets/{id}/versions`. Downstream consumers unaware of the version update continue to receive the current non-archived version by default. This versioning ensures reproducibility of modeling results tied to specific dataset versions.

### 8.5 Exploratory Visualization

A user examining a specific dataset in the web interface triggers the `HeatmapCanvas` component, which progressively loads feature blocks from the paginated matrix endpoint and renders them onto a `<canvas>` element with virtual scrolling. Box-and-whisker plots of per-sample distributions are rendered client-side by Plotly.js. This visualization layer is built on top of the standardized matrix representation and serves as a quality-check tool prior to export for modeling.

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

### 10.1 Comparison with Existing Resources

BioMedPlatform differs from existing resources in its primary function: it is a standardization and normalization layer, not a search engine or deposition archive. Expression Atlas provides curated re-analyses of RNA-seq data but does not enforce a manifest-driven ingestion schema, does not support PTM or time-series modalities, and does not produce a unified feature–sample–measurement output format. PRIDE stores proteomics depositions but does not normalize them into an analysis-ready relational schema or integrate RNA-seq data. GEO archives raw submissions without enforcing structural consistency, metadata completeness, or cross-modality alignment. ProteomicsDB integrates mass-spectrometry data across human tissues but does not support time-series experiments or provide a manifest-driven ingestion pipeline that enforces structural constraints.

The primary architectural distinction is the **manifest-driven ingestion pipeline** that enforces structural and metadata consistency at the point of entry, producing a unified schema that downstream modeling frameworks can consume without ad-hoc preprocessing. Search, visualization, and API access are secondary capabilities enabled by this standardized foundation.

### 10.2 Advantages

- **Analysis-ready output**: Datasets exit the ingestion pipeline in a unified feature–sample–measurement schema with explicit units, measurement types, and ontology-controlled metadata—directly consumable by ODE/PDE solvers, ML/DL frameworks, and statistical pipelines.
- **Manifest-driven quality enforcement**: Structural validation at ingestion eliminates the heterogeneity that makes raw public data unusable without manual reformatting.
- **Cross-modality alignment**: RNA-seq, PTM, and time-series data share a single relational schema, enabling integrative modeling tasks that span transcriptomic and proteomic modalities.
- **Time-series as a first-class modality**: Explicit temporal metadata (timepoints, time units, ordered labels) supports trajectory-based modeling without requiring users to reconstruct temporal structure from unstructured sample annotations.
- **Versioned, provenance-tracked data**: Full audit logs and dataset versioning with lineage chains ensure that modeling results can be tied to specific dataset versions for reproducibility.

### 10.3 Limitations

The current implementation ingests data through a structured manifest format, which requires upfront data preparation by depositors. Support for direct ingestion of standard raw formats (e.g., GEO SOFT, PRIDE XML, MaxQuant output directories, AnnData HDF5) is not yet available. Normalization is currently limited to explicit unit and measurement-type tagging; batch-effect correction, quantile normalization, and cross-study expression scaling are not performed by the platform and remain the responsibility of downstream pipelines. The cross-study trajectory endpoint retrieves exact feature name matches; synonym resolution and ortholog mapping are not yet implemented.

---

## 11. Conclusion

BioMedPlatform provides a manifest-driven standardization, normalization, and digitization layer for multi-omics time-series data. By enforcing structural and metadata constraints at ingestion, normalizing quantitative values with explicit semantics, integrating ontology-controlled metadata, and producing a unified feature–sample–measurement schema, BioMedPlatform transforms heterogeneous public omics data into analysis-ready datasets suitable for direct consumption by ODE/PDE solvers, machine-learning pipelines, and statistical frameworks. Secondary capabilities—search, visualization, and API access—are built on this standardized foundation. The platform is designed for extensibility: new modalities, normalization strategies, and ontology sources can be added without disrupting the core schema.

---

## 12. Future Work

Planned extensions to BioMedPlatform include:

- **Direct raw-format ingestion**: Automated parsers for GEO SOFT matrix tables, PRIDE XML exports, MaxQuant output directories, and AnnData/HDF5 files, reducing the manual data preparation burden for depositors.
- **Automated normalization pipelines**: Integration of batch-effect correction (ComBat), quantile normalization, and cross-study expression scaling as optional ingestion-time transformations, producing modeling-ready quantitative values without downstream preprocessing.
- **Semantic feature matching**: Integration of gene and protein synonym databases (HGNC, UniProt ID mapping) to resolve equivalent analyte identifiers across studies that use different naming conventions.
- **Ortholog-mapped cross-species alignment**: Cross-species expression trajectory alignment via ortholog mapping tables, enabling comparative modeling across organisms.
- **Graph-based ontology traversal**: Hierarchical ontology queries (e.g., all tissues within "respiratory tract") using OBO Foundry ontology graphs, improving metadata-driven dataset selection for modeling studies.
- **Export adapters for modeling frameworks**: Direct export to formats consumed by ODE/PDE solvers (SBML-compatible CSV), ML frameworks (NumPy/PyTorch tensors), and statistical environments (SummarizedExperiment RDS).
- **Federated standardization**: A GA4GH DRS-compatible interface enabling federated ingestion and normalization across remote BioMedPlatform instances.

---

## Availability

BioMedPlatform source code is available at [https://github.com/bibymaths/platform-dev](https://github.com/bibymaths/platform-dev) under an open-source licence. Full API documentation is available at the `/docs` and `/redoc` endpoints of a deployed instance. Documentation is published at [https://bibymaths.github.io/platform-dev/](https://bibymaths.github.io/platform-dev/). Deployment requires Docker Compose; a complete getting-started guide is provided in the platform documentation.

---

## Acknowledgements

The authors thank contributors to the FastAPI, SQLAlchemy, Next.js, Pydantic, and Plotly.js projects, without which the platform could not have been constructed in its current form.
