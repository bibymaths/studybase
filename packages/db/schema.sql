-- GENERATED FILE: do not edit.
--
-- The PostgreSQL schema produced by the Alembic migrations in
-- apps/api/alembic/versions and apps/api/packs/*/migrations (all packs on).  Regenerate with:
--     python apps/api/scripts/dump_schema.py
-- Build a database with:  python apps/api/db_migrate.py

BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE audit_logs (
    id BIGSERIAL NOT NULL,
    table_name TEXT NOT NULL,
    record_id BIGINT NOT NULL,
    operation TEXT NOT NULL,
    old_data JSONB,
    new_data JSONB,
    changed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id TEXT,
    PRIMARY KEY (id),
    CONSTRAINT audit_logs_operation_check CHECK (operation IN ('INSERT','UPDATE','DELETE'))
);

CREATE INDEX idx_audit_logs_table_record ON audit_logs (table_name, record_id);

CREATE TABLE ontology_terms (
    id BIGSERIAL NOT NULL,
    term_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    ontology TEXT,
    PRIMARY KEY (id)
);

CREATE TABLE studies (
    id BIGSERIAL NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    publication JSONB,
    ontology JSONB,
    accessions JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    is_deleted BOOLEAN DEFAULT false NOT NULL,
    search_vector TSVECTOR,
    PRIMARY KEY (id)
);

CREATE TABLE annotations (
    id BIGSERIAL NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id BIGINT NOT NULL,
    term_id BIGINT,
    note TEXT,
    PRIMARY KEY (id),
    CONSTRAINT annotations_entity_type_check CHECK (entity_type IN ('sample','feature','dataset')),
    FOREIGN KEY(term_id) REFERENCES ontology_terms (id) ON DELETE CASCADE
);

CREATE TABLE datasets (
    id BIGSERIAL NOT NULL,
    study_id BIGINT,
    name TEXT NOT NULL,
    description TEXT,
    modality TEXT NOT NULL,
    time_unit TEXT,
    status TEXT,
    dataset_qc_metrics JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    is_deleted BOOLEAN DEFAULT false NOT NULL,
    version INTEGER DEFAULT 1 NOT NULL,
    version_tag TEXT DEFAULT 'v1' NOT NULL,
    is_archived BOOLEAN DEFAULT false NOT NULL,
    previous_version_id BIGINT,
    PRIMARY KEY (id),
    CONSTRAINT datasets_modality_check CHECK (modality IN ('rna_seq','ptm','time_series')),
    CONSTRAINT datasets_status_check CHECK (status IS NULL OR status IN ('ok','requires_curator_review')),
    FOREIGN KEY(previous_version_id) REFERENCES datasets (id) ON DELETE SET NULL,
    FOREIGN KEY(study_id) REFERENCES studies (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX idx_datasets_unique_previous_version ON datasets (previous_version_id) WHERE previous_version_id IS NOT NULL;

CREATE TABLE features (
    id BIGSERIAL NOT NULL,
    dataset_id BIGINT,
    name TEXT NOT NULL,
    description TEXT,
    feature_type TEXT NOT NULL,
    meta JSONB,
    PRIMARY KEY (id),
    CONSTRAINT features_feature_type_check CHECK (feature_type IN ('gene','transcript','protein','peptide','ptm_site','custom')),
    FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE
);

CREATE INDEX idx_features_dataset ON features (dataset_id);

CREATE INDEX idx_features_name_lower ON features (lower(name));

CREATE TABLE provenance (
    id BIGSERIAL NOT NULL,
    dataset_id BIGINT,
    entity_type TEXT NOT NULL,
    entity_id BIGINT NOT NULL,
    description TEXT,
    details JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    PRIMARY KEY (id),
    CONSTRAINT provenance_entity_type_check CHECK (entity_type IN ('sample','feature','measurement','file')),
    FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE
);

CREATE TABLE timepoints (
    id BIGSERIAL NOT NULL,
    dataset_id BIGINT,
    label TEXT NOT NULL,
    time_value TIMESTAMP WITH TIME ZONE,
    description TEXT,
    PRIMARY KEY (id),
    FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE
);

CREATE TABLE samples (
    id BIGSERIAL NOT NULL,
    dataset_id BIGINT,
    name TEXT NOT NULL,
    description TEXT,
    sample_type TEXT,
    timepoint_id BIGINT,
    meta JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE,
    CONSTRAINT fk_samples_timepoint FOREIGN KEY(timepoint_id) REFERENCES timepoints (id) ON DELETE SET NULL
);

CREATE INDEX idx_samples_dataset ON samples (dataset_id);

CREATE TABLE assays (
    id BIGSERIAL NOT NULL,
    sample_id BIGINT,
    name TEXT NOT NULL,
    description TEXT,
    assay_type TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE
);

CREATE TABLE files (
    id BIGSERIAL NOT NULL,
    dataset_id BIGINT,
    sample_id BIGINT,
    path TEXT NOT NULL,
    file_type TEXT NOT NULL,
    size_bytes BIGINT,
    checksum TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    description TEXT,
    PRIMARY KEY (id),
    FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE,
    CONSTRAINT fk_files_sample FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE SET NULL
);

CREATE TABLE measurements (
    id BIGSERIAL NOT NULL,
    sample_id BIGINT NOT NULL,
    feature_id BIGINT NOT NULL,
    timepoint_id BIGINT,
    value DOUBLE PRECISION NOT NULL,
    unit TEXT,
    measurement_type TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    is_deleted BOOLEAN DEFAULT false NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE,
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE,
    CONSTRAINT fk_measurement_timepoint FOREIGN KEY(timepoint_id) REFERENCES timepoints (id) ON DELETE SET NULL
);

CREATE INDEX idx_measurements_feature ON measurements (feature_id);

CREATE INDEX idx_measurements_sample ON measurements (sample_id);

CREATE INDEX IF NOT EXISTS idx_studies_fts ON studies USING GIN (search_vector);

CREATE INDEX IF NOT EXISTS idx_studies_ontology ON studies USING GIN (ontology);

CREATE OR REPLACE FUNCTION studies_search_vector_update()
    RETURNS TRIGGER LANGUAGE plpgsql AS $$
    BEGIN
        NEW.search_vector :=
            to_tsvector('english',
                coalesce(NEW.name, '') || ' ' || coalesce(NEW.description, ''));
        RETURN NEW;
    END;
    $$;

CREATE TRIGGER trg_studies_search_vector
        BEFORE INSERT OR UPDATE OF name, description ON studies
        FOR EACH ROW EXECUTE FUNCTION studies_search_vector_update();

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

CREATE TRIGGER trg_audit_studies AFTER INSERT OR UPDATE OR DELETE ON studies FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn();

CREATE TRIGGER trg_audit_datasets AFTER INSERT OR UPDATE OR DELETE ON datasets FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn();

CREATE TRIGGER trg_audit_measurements AFTER INSERT OR UPDATE OR DELETE ON measurements FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn();

INSERT INTO alembic_version (version_num) VALUES ('0001') RETURNING alembic_version.version_num;

-- Running upgrade  -> ptm_0001

CREATE TABLE proteins (
    feature_id BIGINT NOT NULL,
    accession TEXT,
    description TEXT,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

CREATE TABLE peptides (
    feature_id BIGINT NOT NULL,
    protein_feature_id BIGINT,
    sequence TEXT NOT NULL,
    start_position INTEGER,
    end_position INTEGER,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE,
    FOREIGN KEY(protein_feature_id) REFERENCES proteins (feature_id) ON DELETE CASCADE
);

CREATE TABLE ptm_sites (
    feature_id BIGINT NOT NULL,
    peptide_feature_id BIGINT,
    site_position INTEGER NOT NULL,
    modification TEXT NOT NULL,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE,
    FOREIGN KEY(peptide_feature_id) REFERENCES peptides (feature_id) ON DELETE CASCADE
);

CREATE TABLE ptm_measurements (
    id BIGSERIAL NOT NULL,
    sample_id BIGINT NOT NULL,
    ptm_feature_id BIGINT NOT NULL,
    intensity DOUBLE PRECISION NOT NULL,
    log2ratio DOUBLE PRECISION,
    PRIMARY KEY (id),
    FOREIGN KEY(ptm_feature_id) REFERENCES ptm_sites (feature_id) ON DELETE CASCADE,
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE
);

CREATE INDEX idx_ptm_measurements_ptm ON ptm_measurements (ptm_feature_id);

UPDATE alembic_version SET version_num='ptm_0001' WHERE alembic_version.version_num = '0001';

-- Running upgrade 0001 -> 0002

ALTER TABLE datasets DROP CONSTRAINT datasets_modality_check;

ALTER TABLE features DROP CONSTRAINT features_feature_type_check;

CREATE INDEX IF NOT EXISTS idx_features_name_lower ON features (lower(name));

INSERT INTO alembic_version (version_num) VALUES ('0002') RETURNING alembic_version.version_num;

-- Running upgrade  -> variants_0001

CREATE TABLE variant_features (
    feature_id BIGINT NOT NULL,
    chromosome TEXT NOT NULL,
    position BIGINT NOT NULL,
    ref TEXT NOT NULL,
    alt TEXT NOT NULL,
    rsid TEXT,
    gene_symbol TEXT,
    consequence TEXT,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

CREATE INDEX idx_variant_features_locus ON variant_features (chromosome, position);

CREATE TABLE genotype_calls (
    id BIGSERIAL NOT NULL,
    sample_id BIGINT NOT NULL,
    variant_feature_id BIGINT NOT NULL,
    genotype TEXT NOT NULL,
    depth INTEGER,
    quality DOUBLE PRECISION,
    PRIMARY KEY (id),
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE,
    FOREIGN KEY(variant_feature_id) REFERENCES variant_features (feature_id) ON DELETE CASCADE
);

CREATE INDEX idx_genotype_calls_variant ON genotype_calls (variant_feature_id);

UPDATE alembic_version SET version_num='variants_0001' WHERE alembic_version.version_num = '0002';

-- Running upgrade  -> rnaseq_0001

CREATE TABLE gene_features (
    feature_id BIGINT NOT NULL,
    gene_symbol TEXT,
    gene_name TEXT,
    chromosome TEXT,
    start_position BIGINT,
    end_position BIGINT,
    strand TEXT,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

CREATE TABLE expression_measurements (
    id BIGSERIAL NOT NULL,
    sample_id BIGINT NOT NULL,
    gene_feature_id BIGINT NOT NULL,
    count_value DOUBLE PRECISION,
    tpm_value DOUBLE PRECISION,
    PRIMARY KEY (id),
    FOREIGN KEY(gene_feature_id) REFERENCES gene_features (feature_id) ON DELETE CASCADE,
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE
);

CREATE INDEX idx_expression_measurements_gene ON expression_measurements (gene_feature_id);

CREATE TABLE transcript_features (
    feature_id BIGINT NOT NULL,
    gene_feature_id BIGINT,
    transcript_id TEXT,
    transcript_name TEXT,
    isoform TEXT,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE,
    FOREIGN KEY(gene_feature_id) REFERENCES gene_features (feature_id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('rnaseq_0001') RETURNING alembic_version.version_num;

-- Running upgrade  -> scrnaseq_0001

CREATE TABLE cell_annotations (
    sample_id BIGINT NOT NULL,
    barcode TEXT,
    cell_type_cl TEXT,
    cell_type_label TEXT,
    cluster TEXT,
    n_genes INTEGER,
    n_counts INTEGER,
    pct_mito DOUBLE PRECISION,
    PRIMARY KEY (sample_id),
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('scrnaseq_0001') RETURNING alembic_version.version_num;

-- Running upgrade  -> proteomics_0001

CREATE TABLE protein_groups (
    feature_id BIGINT NOT NULL,
    accessions JSONB,
    gene_names TEXT,
    n_peptides INTEGER,
    quantification TEXT,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('proteomics_0001') RETURNING alembic_version.version_num;

-- Running upgrade  -> microbiome_0001

CREATE TABLE taxon_features (
    feature_id BIGINT NOT NULL,
    ncbi_taxon_id INTEGER,
    rank TEXT,
    lineage TEXT,
    sequence_id TEXT,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('microbiome_0001') RETURNING alembic_version.version_num;

-- Running upgrade  -> methylation_0001

CREATE TABLE cpg_features (
    feature_id BIGINT NOT NULL,
    probe_id TEXT,
    chromosome TEXT,
    position BIGINT,
    gene_symbol TEXT,
    island_relation TEXT,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('methylation_0001') RETURNING alembic_version.version_num;

-- Running upgrade  -> metabolomics_0001

CREATE TABLE metabolite_features (
    feature_id BIGINT NOT NULL,
    hmdb_id TEXT,
    chebi_id TEXT,
    kegg_id TEXT,
    inchikey TEXT,
    formula TEXT,
    mz DOUBLE PRECISION,
    retention_time DOUBLE PRECISION,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('metabolomics_0001') RETURNING alembic_version.version_num;

-- Running upgrade  -> lipidomics_0001

CREATE TABLE lipid_features (
    feature_id BIGINT NOT NULL,
    lipid_maps_id TEXT,
    swisslipids_id TEXT,
    lipid_class TEXT,
    shorthand TEXT,
    mz DOUBLE PRECISION,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('lipidomics_0001') RETURNING alembic_version.version_num;

-- Running upgrade  -> epigenomics_0001

CREATE TABLE region_features (
    feature_id BIGINT NOT NULL,
    chromosome TEXT NOT NULL,
    start BIGINT NOT NULL,
    "end" BIGINT NOT NULL,
    strand TEXT,
    assay TEXT,
    target TEXT,
    nearest_gene TEXT,
    PRIMARY KEY (feature_id),
    FOREIGN KEY(feature_id) REFERENCES features (id) ON DELETE CASCADE
);

CREATE INDEX idx_region_features_locus ON region_features (chromosome, start);

INSERT INTO alembic_version (version_num) VALUES ('epigenomics_0001') RETURNING alembic_version.version_num;

-- Running upgrade 0002 -> 0003

CREATE TABLE users (
    id BIGSERIAL NOT NULL,
    username TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    is_active BOOLEAN DEFAULT true NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    PRIMARY KEY (id),
    CONSTRAINT users_role_check CHECK (role IN ('viewer','curator','admin')),
    UNIQUE (username)
);

INSERT INTO alembic_version (version_num) VALUES ('0003') RETURNING alembic_version.version_num;

COMMIT;
