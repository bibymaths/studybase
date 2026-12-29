"""
SQLAlchemy models for the bioinformatics platform.

These models are the one source of the schema.  Change them, then add an
Alembic migration (``alembic revision --autogenerate``) and regenerate
``packages/db/schema.sql`` (``python scripts/dump_schema.py``); the test suite
checks that the models, the migrations and schema.sql agree.
"""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
)
from sqlalchemy import false as sa_false
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import JSONB as _PG_JSONB
from sqlalchemy.dialects.postgresql import TSVECTOR as _PG_TSVECTOR
from sqlalchemy.orm import relationship

import search_fts
from database import Base

# Use BIGINT on PostgreSQL, INTEGER on other engines (e.g., SQLite for tests).
_PK_TYPE = BigInteger().with_variant(Integer, "sqlite")
_FK_TYPE = BigInteger().with_variant(Integer, "sqlite")

# Use JSONB on PostgreSQL (better indexing/operators), fall back to JSON on SQLite.
# none_as_null: a Python None is stored as SQL NULL, not as the JSON literal
# 'null', so a missing value stays missing (and ``IS NULL`` finds it).
_JSONB = _PG_JSONB(none_as_null=True).with_variant(JSON(none_as_null=True), "sqlite")

# Use TSVECTOR on PostgreSQL for full-text search, fall back to Text on SQLite.
_TSVECTOR = _PG_TSVECTOR().with_variant(Text, "sqlite")


class AuditLog(Base):
    """Records every INSERT, UPDATE, or soft-DELETE on studies/datasets/measurements.

    On PostgreSQL this table is populated automatically by the
    ``audit_log_trigger_fn`` trigger.  The model is defined here so the API
    can read and expose audit entries via the /audit-logs endpoint.
    """

    __tablename__ = "audit_logs"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    table_name = Column(Text, nullable=False)
    record_id = Column(_FK_TYPE, nullable=False)
    operation = Column(Text, nullable=False)
    old_data = Column(_JSONB)
    new_data = Column(_JSONB)
    changed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    user_id = Column(Text)

    __table_args__ = (
        CheckConstraint(
            "operation IN ('INSERT','UPDATE','DELETE')", name="audit_logs_operation_check"
        ),
        Index("idx_audit_logs_table_record", "table_name", "record_id"),
    )


class Study(Base):
    __tablename__ = "studies"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    name = Column(Text, nullable=False)
    description = Column(Text)
    publication = Column(_JSONB)
    ontology = Column(_JSONB)
    accessions = Column(_JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
    is_deleted = Column(Boolean, nullable=False, default=False, server_default=sa_false())
    search_vector = Column(_TSVECTOR)

    datasets = relationship("Dataset", back_populates="study")


# SQLite full-text search over studies (PostgreSQL uses search_vector).
search_fts.register(Study.__table__)


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    study_id = Column(_FK_TYPE, ForeignKey("studies.id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    modality = Column(Text, nullable=False)
    time_unit = Column(Text)
    status = Column(Text)
    dataset_qc_metrics = Column(_JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
    is_deleted = Column(Boolean, nullable=False, default=False, server_default=sa_false())
    version = Column(Integer, nullable=False, default=1, server_default=sa_text("1"))
    version_tag = Column(Text, nullable=False, default="v1", server_default="v1")
    is_archived = Column(Boolean, nullable=False, default=False, server_default=sa_false())
    previous_version_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="SET NULL"))

    study = relationship("Study", back_populates="datasets")
    samples = relationship("Sample", back_populates="dataset")
    features = relationship("Feature", back_populates="dataset")
    files = relationship("File", back_populates="dataset")

    __table_args__ = (
        CheckConstraint(
            "modality IN ('rna_seq','ptm','time_series')", name="datasets_modality_check"
        ),
        CheckConstraint(
            "status IS NULL OR status IN ('ok','requires_curator_review')",
            name="datasets_status_check",
        ),
        # Each dataset version may have at most one direct successor.
        # On PostgreSQL the partial WHERE clause skips NULL entries (an
        # optimisation); on SQLite the full unique index is created instead
        # – both databases already treat NULLs as distinct so multiple root
        # versions (previous_version_id IS NULL) are always allowed.
        Index(
            "idx_datasets_unique_previous_version",
            "previous_version_id",
            unique=True,
            postgresql_where=sa_text("previous_version_id IS NOT NULL"),
        ),
    )


class Timepoint(Base):
    __tablename__ = "timepoints"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    label = Column(Text, nullable=False)
    time_value = Column(DateTime(timezone=True))
    description = Column(Text)

    dataset = relationship("Dataset")
    samples = relationship("Sample", back_populates="timepoint")


class Sample(Base):
    __tablename__ = "samples"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    sample_type = Column(Text)
    timepoint_id = Column(
        _FK_TYPE, ForeignKey("timepoints.id", ondelete="SET NULL", name="fk_samples_timepoint")
    )
    meta = Column(_JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())

    dataset = relationship("Dataset", back_populates="samples")
    timepoint = relationship("Timepoint", back_populates="samples")
    measurements = relationship("Measurement", back_populates="sample")
    files = relationship("File", back_populates="sample")
    assays = relationship("Assay", back_populates="sample")

    __table_args__ = (Index("idx_samples_dataset", "dataset_id"),)


class Assay(Base):
    __tablename__ = "assays"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    assay_type = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    sample = relationship("Sample", back_populates="assays")


class Feature(Base):
    __tablename__ = "features"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    feature_type = Column(Text, nullable=False)
    meta = Column(_JSONB)

    dataset = relationship("Dataset", back_populates="features")
    measurements = relationship("Measurement", back_populates="feature")

    # One-to-one relationships to specialised feature tables
    gene = relationship("GeneFeature", uselist=False, back_populates="feature")
    protein = relationship("Protein", uselist=False, back_populates="feature")
    peptide = relationship("Peptide", uselist=False, back_populates="feature")
    ptm_site = relationship("PtmSite", uselist=False, back_populates="feature")
    transcript = relationship("TranscriptFeature", uselist=False, back_populates="feature")

    __table_args__ = (
        CheckConstraint(
            "feature_type IN ('gene','transcript','protein','peptide','ptm_site','custom')",
            name="features_feature_type_check",
        ),
        Index("idx_features_dataset", "dataset_id"),
        Index("idx_features_name_lower", func.lower(name)),
    )


class Measurement(Base):
    __tablename__ = "measurements"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), nullable=False)
    timepoint_id = Column(
        _FK_TYPE, ForeignKey("timepoints.id", ondelete="SET NULL", name="fk_measurement_timepoint")
    )
    value = Column(Double, nullable=False)
    unit = Column(Text)
    measurement_type = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    is_deleted = Column(Boolean, nullable=False, default=False, server_default=sa_false())

    sample = relationship("Sample", back_populates="measurements")
    feature = relationship("Feature", back_populates="measurements")
    timepoint = relationship("Timepoint")

    __table_args__ = (
        Index("idx_measurements_sample", "sample_id"),
        Index("idx_measurements_feature", "feature_id"),
    )


class File(Base):
    __tablename__ = "files"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    sample_id = Column(
        _FK_TYPE, ForeignKey("samples.id", ondelete="SET NULL", name="fk_files_sample")
    )
    path = Column(Text, nullable=False)
    file_type = Column(Text, nullable=False)
    size_bytes = Column(BigInteger)
    checksum = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    description = Column(Text)

    dataset = relationship("Dataset", back_populates="files")
    sample = relationship("Sample", back_populates="files")


class Provenance(Base):
    """Where an entity of a dataset came from (processing steps, sources)."""

    __tablename__ = "provenance"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    entity_type = Column(Text, nullable=False)
    entity_id = Column(_FK_TYPE, nullable=False)
    description = Column(Text)
    details = Column(_JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('sample','feature','measurement','file')",
            name="provenance_entity_type_check",
        ),
    )


class OntologyTerm(Base):
    __tablename__ = "ontology_terms"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    term_id = Column(Text, nullable=False)
    name = Column(Text, nullable=False)
    description = Column(Text)
    ontology = Column(Text)


class Annotation(Base):
    """An ontology term attached to a sample, feature or dataset."""

    __tablename__ = "annotations"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    entity_type = Column(Text, nullable=False)
    entity_id = Column(_FK_TYPE, nullable=False)
    term_id = Column(_FK_TYPE, ForeignKey("ontology_terms.id", ondelete="CASCADE"))
    note = Column(Text)

    term = relationship("OntologyTerm")

    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('sample','feature','dataset')", name="annotations_entity_type_check"
        ),
    )


# RNA-seq specific models
class GeneFeature(Base):
    __tablename__ = "gene_features"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    gene_symbol = Column(Text)
    gene_name = Column(Text)
    chromosome = Column(Text)
    start_position = Column(BigInteger)
    end_position = Column(BigInteger)
    strand = Column(Text)

    feature = relationship("Feature", back_populates="gene")
    transcripts = relationship("TranscriptFeature", back_populates="gene_feature")


class TranscriptFeature(Base):
    __tablename__ = "transcript_features"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    gene_feature_id = Column(_FK_TYPE, ForeignKey("gene_features.feature_id", ondelete="CASCADE"))
    transcript_id = Column(Text)
    transcript_name = Column(Text)
    isoform = Column(Text)

    feature = relationship("Feature", back_populates="transcript")
    gene_feature = relationship("GeneFeature", back_populates="transcripts")


class ExpressionMeasurement(Base):
    __tablename__ = "expression_measurements"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    gene_feature_id = Column(
        _FK_TYPE, ForeignKey("gene_features.feature_id", ondelete="CASCADE"), nullable=False
    )
    count_value = Column(Double)
    tpm_value = Column(Double)

    sample = relationship("Sample")
    gene_feature = relationship("GeneFeature")

    __table_args__ = (Index("idx_expression_measurements_gene", "gene_feature_id"),)


# Proteomics/PTM specific models
class Protein(Base):
    __tablename__ = "proteins"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    accession = Column(Text)
    description = Column(Text)

    feature = relationship("Feature", back_populates="protein")
    peptides = relationship("Peptide", back_populates="protein")


class Peptide(Base):
    __tablename__ = "peptides"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    protein_feature_id = Column(_FK_TYPE, ForeignKey("proteins.feature_id", ondelete="CASCADE"))
    sequence = Column(Text, nullable=False)
    start_position = Column(Integer)
    end_position = Column(Integer)

    feature = relationship("Feature", back_populates="peptide")
    protein = relationship("Protein", back_populates="peptides")
    ptm_sites = relationship("PtmSite", back_populates="peptide")


class PtmSite(Base):
    __tablename__ = "ptm_sites"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    peptide_feature_id = Column(_FK_TYPE, ForeignKey("peptides.feature_id", ondelete="CASCADE"))
    site_position = Column(Integer, nullable=False)
    modification = Column(Text, nullable=False)

    feature = relationship("Feature", back_populates="ptm_site")
    peptide = relationship("Peptide", back_populates="ptm_sites")
    measurements = relationship("PtmMeasurement", back_populates="ptm_site")


class PtmMeasurement(Base):
    __tablename__ = "ptm_measurements"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    ptm_feature_id = Column(
        _FK_TYPE, ForeignKey("ptm_sites.feature_id", ondelete="CASCADE"), nullable=False
    )
    intensity = Column(Double, nullable=False)
    log2ratio = Column(Double)

    sample = relationship("Sample")
    ptm_site = relationship("PtmSite", back_populates="measurements")

    __table_args__ = (Index("idx_ptm_measurements_ptm", "ptm_feature_id"),)
