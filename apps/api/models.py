"""
SQLAlchemy models for Studybase.

These models are the one source of the schema.  Change them, then add an
Alembic migration (``alembic revision --autogenerate``) and regenerate
``packages/db/schema.sql`` (``python scripts/dump_schema.py``); the test suite
checks that the models, the migrations and schema.sql agree.
"""

from __future__ import annotations

from sqlalchemy import (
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
from sqlalchemy import true as sa_true
from sqlalchemy.orm import relationship

import coltypes
import packkit
import search_fts
from database import Base

# Shared column types (see coltypes.py); the underscore names are kept for importers.
_PK_TYPE = coltypes.PK_TYPE
_FK_TYPE = coltypes.FK_TYPE
_JSONB = coltypes.JSONB
_TSVECTOR = coltypes.TSVECTOR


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


class User(Base):
    """Someone who can log in (AUTH_MODE=jwt).  Roles: viewer < curator < admin."""

    __tablename__ = "users"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    username = Column(Text, nullable=False, unique=True)
    #: scrypt hash (auth.hash_password); never the password itself.
    password_hash = Column(Text, nullable=False)
    role = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, server_default=sa_true())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("role IN ('viewer','curator','admin')", name="users_role_check"),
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

    # One-to-one links to pack tables (feature.gene, feature.ptm_site, ...) are
    # added by the packs as backrefs.

    __table_args__ = (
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


# Tables of the enabled packs (packs/<name>/models.py) join this metadata.
packkit.load_models()
