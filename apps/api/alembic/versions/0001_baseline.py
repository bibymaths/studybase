"""baseline: the schema of packages/db/schema.sql before migrations existed

Existing databases built from the old schema.sql already have this schema:
mark them with ``python db_migrate.py stamp 0001`` instead of upgrading.

Revision ID: 0001
Revises:
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("table_name", sa.Text(), nullable=False),
        sa.Column(
            "record_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column(
            "old_data",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column(
            "new_data",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("user_id", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "operation IN ('INSERT','UPDATE','DELETE')", name="audit_logs_operation_check"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("audit_logs", schema=None) as batch_op:
        batch_op.create_index(
            "idx_audit_logs_table_record", ["table_name", "record_id"], unique=False
        )

    op.create_table(
        "ontology_terms",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("term_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("ontology", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "studies",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "publication",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column(
            "ontology",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column(
            "accessions",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "search_vector", postgresql.TSVECTOR().with_variant(sa.Text(), "sqlite"), nullable=True
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "annotations",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column(
            "entity_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("term_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "entity_type IN ('sample','feature','dataset')", name="annotations_entity_type_check"
        ),
        sa.ForeignKeyConstraint(["term_id"], ["ontology_terms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "datasets",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("study_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("modality", sa.Text(), nullable=False),
        sa.Column("time_unit", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column(
            "dataset_qc_metrics",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("version_tag", sa.Text(), server_default="v1", nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "previous_version_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.CheckConstraint(
            "modality IN ('rna_seq','ptm','time_series')", name="datasets_modality_check"
        ),
        sa.CheckConstraint(
            "status IS NULL OR status IN ('ok','requires_curator_review')",
            name="datasets_status_check",
        ),
        sa.ForeignKeyConstraint(["previous_version_id"], ["datasets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["study_id"], ["studies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("datasets", schema=None) as batch_op:
        batch_op.create_index(
            "idx_datasets_unique_previous_version",
            ["previous_version_id"],
            unique=True,
            postgresql_where=sa.text("previous_version_id IS NOT NULL"),
        )

    op.create_table(
        "features",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "dataset_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("feature_type", sa.Text(), nullable=False),
        sa.Column(
            "meta",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.CheckConstraint(
            "feature_type IN ('gene','transcript','protein','peptide','ptm_site','custom')",
            name="features_feature_type_check",
        ),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("features", schema=None) as batch_op:
        batch_op.create_index("idx_features_dataset", ["dataset_id"], unique=False)
    op.create_index("idx_features_name_lower", "features", [sa.text("lower(name)")])

    op.create_table(
        "provenance",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "dataset_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column(
            "entity_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.CheckConstraint(
            "entity_type IN ('sample','feature','measurement','file')",
            name="provenance_entity_type_check",
        ),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "timepoints",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "dataset_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("time_value", sa.DateTime(timezone=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "gene_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("gene_symbol", sa.Text(), nullable=True),
        sa.Column("gene_name", sa.Text(), nullable=True),
        sa.Column("chromosome", sa.Text(), nullable=True),
        sa.Column("start_position", sa.BigInteger(), nullable=True),
        sa.Column("end_position", sa.BigInteger(), nullable=True),
        sa.Column("strand", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "proteins",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("accession", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "samples",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "dataset_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sample_type", sa.Text(), nullable=True),
        sa.Column(
            "timepoint_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column(
            "meta",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["timepoint_id"], ["timepoints.id"], name="fk_samples_timepoint", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("samples", schema=None) as batch_op:
        batch_op.create_index("idx_samples_dataset", ["dataset_id"], unique=False)

    op.create_table(
        "assays",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("sample_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("assay_type", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "expression_measurements",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "sample_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "gene_feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("count_value", sa.Double(), nullable=True),
        sa.Column("tpm_value", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(
            ["gene_feature_id"], ["gene_features.feature_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("expression_measurements", schema=None) as batch_op:
        batch_op.create_index("idx_expression_measurements_gene", ["gene_feature_id"], unique=False)

    op.create_table(
        "files",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "dataset_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column("sample_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("file_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("checksum", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["sample_id"], ["samples.id"], name="fk_files_sample", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "measurements",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "sample_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "timepoint_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=True),
        sa.Column("measurement_type", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True
        ),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["timepoint_id"],
            ["timepoints.id"],
            name="fk_measurement_timepoint",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("measurements", schema=None) as batch_op:
        batch_op.create_index("idx_measurements_feature", ["feature_id"], unique=False)
        batch_op.create_index("idx_measurements_sample", ["sample_id"], unique=False)

    op.create_table(
        "peptides",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "protein_feature_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column("sequence", sa.Text(), nullable=False),
        sa.Column("start_position", sa.Integer(), nullable=True),
        sa.Column("end_position", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["protein_feature_id"], ["proteins.feature_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "transcript_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "gene_feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column("transcript_id", sa.Text(), nullable=True),
        sa.Column("transcript_name", sa.Text(), nullable=True),
        sa.Column("isoform", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["gene_feature_id"], ["gene_features.feature_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "ptm_sites",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "peptide_feature_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column("site_position", sa.Integer(), nullable=False),
        sa.Column("modification", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["peptide_feature_id"], ["peptides.feature_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "ptm_measurements",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "sample_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "ptm_feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("intensity", sa.Double(), nullable=False),
        sa.Column("log2ratio", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["ptm_feature_id"], ["ptm_sites.feature_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("ptm_measurements", schema=None) as batch_op:
        batch_op.create_index("idx_ptm_measurements_ptm", ["ptm_feature_id"], unique=False)

    _raw_ddl_up()


def downgrade() -> None:
    _raw_ddl_down()
    with op.batch_alter_table("ptm_measurements", schema=None) as batch_op:
        batch_op.drop_index("idx_ptm_measurements_ptm")

    op.drop_table("ptm_measurements")
    op.drop_table("ptm_sites")
    op.drop_table("transcript_features")
    op.drop_table("peptides")
    with op.batch_alter_table("measurements", schema=None) as batch_op:
        batch_op.drop_index("idx_measurements_sample")
        batch_op.drop_index("idx_measurements_feature")

    op.drop_table("measurements")
    op.drop_table("files")
    with op.batch_alter_table("expression_measurements", schema=None) as batch_op:
        batch_op.drop_index("idx_expression_measurements_gene")

    op.drop_table("expression_measurements")
    op.drop_table("assays")
    with op.batch_alter_table("samples", schema=None) as batch_op:
        batch_op.drop_index("idx_samples_dataset")

    op.drop_table("samples")
    op.drop_table("proteins")
    op.drop_table("gene_features")
    op.drop_table("timepoints")
    op.drop_table("provenance")
    op.drop_index("idx_features_name_lower", table_name="features")
    with op.batch_alter_table("features", schema=None) as batch_op:
        batch_op.drop_index("idx_features_dataset")

    op.drop_table("features")
    with op.batch_alter_table("datasets", schema=None) as batch_op:
        batch_op.drop_index(
            "idx_datasets_unique_previous_version",
            postgresql_where=sa.text("previous_version_id IS NOT NULL"),
        )

    op.drop_table("datasets")
    op.drop_table("annotations")
    op.drop_table("studies")
    op.drop_table("ontology_terms")
    with op.batch_alter_table("audit_logs", schema=None) as batch_op:
        batch_op.drop_index("idx_audit_logs_table_record")

    op.drop_table("audit_logs")


# ---------------------------------------------------------------------------
# Raw DDL: search index and audit trigger.  Written out here, not imported, so
# this migration never changes when the application code does.
# ---------------------------------------------------------------------------

SQLITE_SEARCH = [
    """CREATE VIRTUAL TABLE IF NOT EXISTS studies_fts USING fts5(
        name, description,
        content='studies', content_rowid='id',
        tokenize='porter unicode61'
    )""",
    """CREATE TRIGGER IF NOT EXISTS studies_fts_ai AFTER INSERT ON studies BEGIN
        INSERT INTO studies_fts(rowid, name, description)
        VALUES (new.id, new.name, new.description);
    END""",
    """CREATE TRIGGER IF NOT EXISTS studies_fts_ad AFTER DELETE ON studies BEGIN
        INSERT INTO studies_fts(studies_fts, rowid, name, description)
        VALUES ('delete', old.id, old.name, old.description);
    END""",
    """CREATE TRIGGER IF NOT EXISTS studies_fts_au AFTER UPDATE OF name, description ON studies
    BEGIN
        INSERT INTO studies_fts(studies_fts, rowid, name, description)
        VALUES ('delete', old.id, old.name, old.description);
        INSERT INTO studies_fts(rowid, name, description)
        VALUES (new.id, new.name, new.description);
    END""",
    "INSERT INTO studies_fts(studies_fts) VALUES ('rebuild')",
]
SQLITE_SEARCH_DOWN = [
    "DROP TRIGGER IF EXISTS studies_fts_au",
    "DROP TRIGGER IF EXISTS studies_fts_ad",
    "DROP TRIGGER IF EXISTS studies_fts_ai",
    "DROP TABLE IF EXISTS studies_fts",
]

POSTGRES_SEARCH = [
    "CREATE INDEX IF NOT EXISTS idx_studies_fts ON studies USING GIN (search_vector)",
    "CREATE INDEX IF NOT EXISTS idx_studies_ontology ON studies USING GIN (ontology)",
    """CREATE OR REPLACE FUNCTION studies_search_vector_update()
    RETURNS TRIGGER LANGUAGE plpgsql AS $$
    BEGIN
        NEW.search_vector :=
            to_tsvector('english',
                coalesce(NEW.name, '') || ' ' || coalesce(NEW.description, ''));
        RETURN NEW;
    END;
    $$""",
    """CREATE TRIGGER trg_studies_search_vector
        BEFORE INSERT OR UPDATE OF name, description ON studies
        FOR EACH ROW EXECUTE FUNCTION studies_search_vector_update()""",
]

# Records writes made outside the API (scripts, psql).  The API writes its own
# audit rows and sets app.audit_by_app, which this trigger then skips.
POSTGRES_AUDIT = [
    """CREATE OR REPLACE FUNCTION audit_log_trigger_fn()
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
$$""",
    "CREATE TRIGGER trg_audit_studies AFTER INSERT OR UPDATE OR DELETE ON studies FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn()",
    "CREATE TRIGGER trg_audit_datasets AFTER INSERT OR UPDATE OR DELETE ON datasets FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn()",
    "CREATE TRIGGER trg_audit_measurements AFTER INSERT OR UPDATE OR DELETE ON measurements FOR EACH ROW EXECUTE FUNCTION audit_log_trigger_fn()",
]
POSTGRES_DOWN = [
    "DROP TRIGGER IF EXISTS trg_audit_measurements ON measurements",
    "DROP TRIGGER IF EXISTS trg_audit_datasets ON datasets",
    "DROP TRIGGER IF EXISTS trg_audit_studies ON studies",
    "DROP FUNCTION IF EXISTS audit_log_trigger_fn()",
    "DROP TRIGGER IF EXISTS trg_studies_search_vector ON studies",
    "DROP FUNCTION IF EXISTS studies_search_vector_update()",
    "DROP INDEX IF EXISTS idx_studies_ontology",
    "DROP INDEX IF EXISTS idx_studies_fts",
]


def _execute(statements: list[str]) -> None:
    for statement in statements:
        op.execute(statement)


def _raw_ddl_up() -> None:
    dialect = op.get_context().dialect.name
    if dialect == "sqlite":
        _execute(SQLITE_SEARCH)
    elif dialect == "postgresql":
        _execute(POSTGRES_SEARCH + POSTGRES_AUDIT)


def _raw_ddl_down() -> None:
    dialect = op.get_context().dialect.name
    if dialect == "sqlite":
        _execute(SQLITE_SEARCH_DOWN)
    elif dialect == "postgresql":
        _execute(POSTGRES_DOWN)
