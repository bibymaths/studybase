-- PostgreSQL schema for the bioinformatics platform

CREATE TABLE IF NOT EXISTS studies (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL,
    description    TEXT,
    created_at     TIMESTAMPTZ DEFAULT now(),
    updated_at     TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS datasets (
    id             BIGSERIAL PRIMARY KEY,
    study_id       BIGINT REFERENCES studies(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    description    TEXT,
    modality       TEXT NOT NULL CHECK (modality IN ('rna_seq','ptm','time_series','alignment')),
    created_at     TIMESTAMPTZ DEFAULT now(),
    updated_at     TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS timepoints (
    id             BIGSERIAL PRIMARY KEY,
    dataset_id     BIGINT REFERENCES datasets(id) ON DELETE CASCADE,
    label          TEXT NOT NULL,
    time_value     TIMESTAMPTZ,
    description    TEXT
);

CREATE TABLE IF NOT EXISTS samples (
    id             BIGSERIAL PRIMARY KEY,
    dataset_id     BIGINT REFERENCES datasets(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    description    TEXT,
    sample_type    TEXT,
    timepoint_id   BIGINT,
    meta           JSONB,
    created_at     TIMESTAMPTZ DEFAULT now(),
    updated_at     TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT fk_samples_timepoint
        FOREIGN KEY (timepoint_id)
        REFERENCES timepoints(id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS assays (
    id             BIGSERIAL PRIMARY KEY,
    sample_id      BIGINT REFERENCES samples(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    description    TEXT,
    assay_type     TEXT,
    created_at     TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS features (
    id             BIGSERIAL PRIMARY KEY,
    dataset_id     BIGINT REFERENCES datasets(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    description    TEXT,
    feature_type   TEXT NOT NULL CHECK (feature_type IN (
        'gene','transcript','protein','peptide','ptm_site','custom'
    )),
    meta           JSONB
);

CREATE TABLE IF NOT EXISTS measurements (
    id             BIGSERIAL PRIMARY KEY,
    sample_id      BIGINT NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
    feature_id     BIGINT NOT NULL REFERENCES features(id) ON DELETE CASCADE,
    timepoint_id   BIGINT,
    value          DOUBLE PRECISION NOT NULL,
    unit           TEXT,
    measurement_type TEXT,
    created_at     TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT fk_measurement_timepoint
        FOREIGN KEY (timepoint_id)
        REFERENCES timepoints(id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS files (
    id             BIGSERIAL PRIMARY KEY,
    dataset_id     BIGINT REFERENCES datasets(id) ON DELETE CASCADE,
    sample_id      BIGINT,
    path           TEXT NOT NULL,
    file_type      TEXT NOT NULL,
    size_bytes     BIGINT,
    checksum       TEXT,
    created_at     TIMESTAMPTZ DEFAULT now(),
    description    TEXT,
    CONSTRAINT fk_files_sample
        FOREIGN KEY (sample_id)
        REFERENCES samples(id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS provenance (
    id             BIGSERIAL PRIMARY KEY,
    dataset_id     BIGINT REFERENCES datasets(id) ON DELETE CASCADE,
    entity_type    TEXT NOT NULL CHECK (entity_type IN ('sample','feature','measurement','file','job')),
    entity_id      BIGINT NOT NULL,
    description    TEXT,
    details        JSONB,
    created_at     TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ontology_terms (
    id             BIGSERIAL PRIMARY KEY,
    term_id        TEXT NOT NULL,
    name           TEXT NOT NULL,
    description    TEXT,
    ontology       TEXT
);

CREATE TABLE IF NOT EXISTS annotations (
    id             BIGSERIAL PRIMARY KEY,
    entity_type    TEXT NOT NULL CHECK (entity_type IN ('sample','feature','dataset')),
    entity_id      BIGINT NOT NULL,
    term_id        BIGINT REFERENCES ontology_terms(id) ON DELETE CASCADE,
    note           TEXT
);

CREATE TABLE IF NOT EXISTS gene_features (
    feature_id     BIGINT PRIMARY KEY REFERENCES features(id) ON DELETE CASCADE,
    gene_symbol    TEXT,
    gene_name      TEXT,
    chromosome     TEXT,
    start_position BIGINT,
    end_position   BIGINT,
    strand         TEXT
);

CREATE TABLE IF NOT EXISTS transcript_features (
    feature_id     BIGINT PRIMARY KEY REFERENCES features(id) ON DELETE CASCADE,
    gene_feature_id BIGINT REFERENCES gene_features(feature_id) ON DELETE CASCADE,
    transcript_id  TEXT,
    transcript_name TEXT,
    isoform        TEXT
);

CREATE TABLE IF NOT EXISTS expression_measurements (
    id             BIGSERIAL PRIMARY KEY,
    sample_id      BIGINT NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
    gene_feature_id BIGINT NOT NULL REFERENCES gene_features(feature_id) ON DELETE CASCADE,
    count_value    DOUBLE PRECISION,
    tpm_value      DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS proteins (
    feature_id     BIGINT PRIMARY KEY REFERENCES features(id) ON DELETE CASCADE,
    accession      TEXT,
    description    TEXT
);

CREATE TABLE IF NOT EXISTS peptides (
    feature_id     BIGINT PRIMARY KEY REFERENCES features(id) ON DELETE CASCADE,
    protein_feature_id BIGINT REFERENCES proteins(feature_id) ON DELETE CASCADE,
    sequence       TEXT NOT NULL,
    start_position INT,
    end_position   INT
);

CREATE TABLE IF NOT EXISTS ptm_sites (
    feature_id     BIGINT PRIMARY KEY REFERENCES features(id) ON DELETE CASCADE,
    peptide_feature_id BIGINT REFERENCES peptides(feature_id) ON DELETE CASCADE,
    site_position  INT NOT NULL,
    modification   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ptm_measurements (
    id             BIGSERIAL PRIMARY KEY,
    sample_id      BIGINT NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
    ptm_feature_id BIGINT NOT NULL REFERENCES ptm_sites(feature_id) ON DELETE CASCADE,
    intensity      DOUBLE PRECISION NOT NULL,
    log2ratio      DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS jobs (
    id             BIGSERIAL PRIMARY KEY,
    dataset_id     BIGINT REFERENCES datasets(id) ON DELETE SET NULL,
    job_type       TEXT NOT NULL CHECK (job_type IN ('global_alignment','local_alignment','lcs')),
    status         TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed')),
    created_at     TIMESTAMPTZ DEFAULT now(),
    started_at     TIMESTAMPTZ,
    completed_at   TIMESTAMPTZ,
    result_file_id BIGINT,
    error_message  TEXT,
    CONSTRAINT fk_jobs_result_file
        FOREIGN KEY (result_file_id)
        REFERENCES files(id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS job_inputs (
    id             BIGSERIAL PRIMARY KEY,
    job_id         BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    file_id        BIGINT NOT NULL REFERENCES files(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS job_outputs (
    id             BIGSERIAL PRIMARY KEY,
    job_id         BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    file_id        BIGINT NOT NULL REFERENCES files(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS job_params (
    id             BIGSERIAL PRIMARY KEY,
    job_id         BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    param_key      TEXT NOT NULL,
    param_value    TEXT
);

CREATE TABLE IF NOT EXISTS job_logs (
    id             BIGSERIAL PRIMARY KEY,
    job_id         BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    log_timestamp  TIMESTAMPTZ DEFAULT now(),
    level          TEXT,
    message        TEXT
);

CREATE INDEX IF NOT EXISTS idx_samples_dataset ON samples (dataset_id);
CREATE INDEX IF NOT EXISTS idx_features_dataset ON features (dataset_id);
CREATE INDEX IF NOT EXISTS idx_measurements_sample ON measurements (sample_id);
CREATE INDEX IF NOT EXISTS idx_measurements_feature ON measurements (feature_id);
CREATE INDEX IF NOT EXISTS idx_expression_measurements_gene ON expression_measurements (gene_feature_id);
CREATE INDEX IF NOT EXISTS idx_ptm_measurements_ptm ON ptm_measurements (ptm_feature_id);