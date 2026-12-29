-- PostgreSQL schema for the bioinformatics platform

-- -------------------------------------------------------------------------
-- Audit log table – records every INSERT/UPDATE/soft-DELETE on the three
-- core entities (studies, datasets, measurements).  Populated automatically
-- by the audit_log_trigger_fn() trigger function defined below.
-- -------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    id          BIGSERIAL PRIMARY KEY,
    table_name  TEXT        NOT NULL,
    record_id   BIGINT      NOT NULL,
    operation   TEXT        NOT NULL CHECK (operation IN ('INSERT','UPDATE','DELETE')),
    old_data    JSONB,
    new_data    JSONB,
    changed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    user_id     TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_table_record
    ON audit_logs (table_name, record_id);

CREATE TABLE IF NOT EXISTS studies (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL,
    description    TEXT,
    publication    JSONB,
    ontology       JSONB,
    accessions     JSONB,
    created_at     TIMESTAMPTZ DEFAULT now(),
    updated_at     TIMESTAMPTZ DEFAULT now(),
    is_deleted     BOOLEAN NOT NULL DEFAULT FALSE,
    search_vector  TSVECTOR
);

CREATE TABLE IF NOT EXISTS datasets (
    id                  BIGSERIAL PRIMARY KEY,
    study_id            BIGINT REFERENCES studies(id) ON DELETE CASCADE,
    name                TEXT NOT NULL,
    description         TEXT,
    modality            TEXT NOT NULL CHECK (modality IN ('rna_seq','ptm','time_series')),
    time_unit           TEXT,
    status              TEXT CHECK (status IS NULL OR status IN ('ok','requires_curator_review')),
    dataset_qc_metrics  JSONB,
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now(),
    is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
    version             INTEGER NOT NULL DEFAULT 1,
    version_tag         TEXT NOT NULL DEFAULT 'v1',
    is_archived         BOOLEAN NOT NULL DEFAULT FALSE,
    previous_version_id BIGINT REFERENCES datasets(id) ON DELETE SET NULL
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
    is_deleted     BOOLEAN NOT NULL DEFAULT FALSE,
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
    entity_type    TEXT NOT NULL CHECK (entity_type IN ('sample','feature','measurement','file')),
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

CREATE INDEX IF NOT EXISTS idx_samples_dataset ON samples (dataset_id);
CREATE INDEX IF NOT EXISTS idx_features_dataset ON features (dataset_id);
-- Functional index for case-insensitive feature name lookups (GET /features/trajectory).
CREATE INDEX IF NOT EXISTS idx_features_name_lower ON features (lower(name));
CREATE INDEX IF NOT EXISTS idx_measurements_sample ON measurements (sample_id);
CREATE INDEX IF NOT EXISTS idx_measurements_feature ON measurements (feature_id);
CREATE INDEX IF NOT EXISTS idx_expression_measurements_gene ON expression_measurements (gene_feature_id);
CREATE INDEX IF NOT EXISTS idx_ptm_measurements_ptm ON ptm_measurements (ptm_feature_id);

-- Enforce that each dataset version has at most one direct successor.
-- NULLs are allowed in multiple rows (root versions have no predecessor).
CREATE UNIQUE INDEX IF NOT EXISTS idx_datasets_unique_previous_version
    ON datasets (previous_version_id)
    WHERE previous_version_id IS NOT NULL;

-- -------------------------------------------------------------------------
-- Full-text search support for studies
-- search_vector is a pre-computed tsvector of name || description so that
-- GIN-indexed @@ queries can run without scanning every row.
-- -------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_studies_fts ON studies USING GIN (search_vector);

-- GIN index on the ontology JSONB column for fast JSONB containment (@>) queries.
CREATE INDEX IF NOT EXISTS idx_studies_ontology ON studies USING GIN (ontology);

-- Trigger function: keep search_vector current whenever name or description change.
CREATE OR REPLACE FUNCTION studies_search_vector_update()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.search_vector :=
        to_tsvector('english',
            coalesce(NEW.name, '') || ' ' || coalesce(NEW.description, ''));
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_studies_search_vector ON studies;
CREATE TRIGGER trg_studies_search_vector
    BEFORE INSERT OR UPDATE OF name, description ON studies
    FOR EACH ROW EXECUTE FUNCTION studies_search_vector_update();

-- Back-fill for rows inserted before the trigger existed.
UPDATE studies
    SET search_vector = to_tsvector('english',
        coalesce(name, '') || ' ' || coalesce(description, ''))
    WHERE search_vector IS NULL;

-- -------------------------------------------------------------------------
-- Audit trigger function
-- Captures old and new row state as JSONB, along with the operation type,
-- a timestamp, and an optional application-level user ID supplied via the
-- session parameter ``app.current_user_id``.
--
-- Soft-deletes (UPDATE where is_deleted flips false → true) are recorded
-- with operation = 'DELETE' so callers can distinguish them from plain edits.
-- -------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION audit_log_trigger_fn()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_user_id   TEXT;
    v_old       JSONB;
    v_new       JSONB;
    v_record_id BIGINT;
    v_operation TEXT;
BEGIN
    -- The API writes its own audit rows (with the acting user) and sets
    -- app.audit_by_app for the transaction; skip so nothing is logged twice.
    IF current_setting('app.audit_by_app', true) = 'on' THEN
        RETURN NULL;
    END IF;

    -- Attempt to read a user ID set by the application layer.
    BEGIN
        v_user_id := current_setting('app.current_user_id', true);
        IF v_user_id = '' THEN
            v_user_id := NULL;
        END IF;
    EXCEPTION WHEN OTHERS THEN
        v_user_id := NULL;
    END;

    IF TG_OP = 'INSERT' THEN
        v_old       := NULL;
        v_new       := to_jsonb(NEW);
        v_record_id := NEW.id;
        v_operation := 'INSERT';
    ELSIF TG_OP = 'UPDATE' THEN
        v_record_id := NEW.id;
        -- Soft-delete: is_deleted toggled false → true; log as DELETE so
        -- readers can distinguish soft-deletes from regular field updates.
        IF OLD.is_deleted IS DISTINCT FROM TRUE AND NEW.is_deleted = TRUE THEN
            v_old       := to_jsonb(OLD);
            v_new       := NULL;
            v_operation := 'DELETE';
        ELSE
            v_old       := to_jsonb(OLD);
            v_new       := to_jsonb(NEW);
            v_operation := 'UPDATE';
        END IF;
    ELSE  -- physical DELETE
        v_old       := to_jsonb(OLD);
        v_new       := NULL;
        v_record_id := OLD.id;
        v_operation := 'DELETE';
    END IF;

    INSERT INTO audit_logs (table_name, record_id, operation, old_data, new_data, changed_at, user_id)
    VALUES (TG_TABLE_NAME, v_record_id, v_operation, v_old, v_new, now(), v_user_id);

    RETURN NULL;
END;
$$;

-- Triggers for studies
DROP TRIGGER IF EXISTS trg_audit_studies ON studies;
CREATE TRIGGER trg_audit_studies
AFTER INSERT OR UPDATE OR DELETE ON studies
FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn();

-- Triggers for datasets
DROP TRIGGER IF EXISTS trg_audit_datasets ON datasets;
CREATE TRIGGER trg_audit_datasets
AFTER INSERT OR UPDATE OR DELETE ON datasets
FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn();

-- Triggers for measurements
DROP TRIGGER IF EXISTS trg_audit_measurements ON measurements;
CREATE TRIGGER trg_audit_measurements
AFTER INSERT OR UPDATE OR DELETE ON measurements
FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn();