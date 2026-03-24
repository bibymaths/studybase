"""
SQLAlchemy models for the bioinformatics platform.

These ORM classes mirror the relational schema defined in
``packages/db/schema.sql``. Relationships are defined to enable
convenient loading of related objects. Not all columns from the
underlying tables are represented here; additional fields can be added
as the platform evolves.
"""
from __future__ import annotations

from sqlalchemy import (
    Column,
    BigInteger,
    Integer,
    String,
    Text,
    Double,
    ForeignKey,
    JSON,
    DateTime,
)
from sqlalchemy.orm import relationship

from database import Base

# Use BIGINT on PostgreSQL, INTEGER on other engines (e.g., SQLite for tests).
_PK_TYPE = BigInteger().with_variant(Integer, "sqlite")
_FK_TYPE = BigInteger().with_variant(Integer, "sqlite")


class Study(Base):
    __tablename__ = "studies"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    name = Column(Text, nullable=False)
    description = Column(Text)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)

    datasets = relationship("Dataset", back_populates="study")


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    study_id = Column(_FK_TYPE, ForeignKey("studies.id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    modality = Column(String, nullable=False)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)

    study = relationship("Study", back_populates="datasets")
    samples = relationship("Sample", back_populates="dataset")
    features = relationship("Feature", back_populates="dataset")
    files = relationship("File", back_populates="dataset")
    jobs = relationship("Job", back_populates="dataset")


class Timepoint(Base):
    __tablename__ = "timepoints"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    label = Column(Text, nullable=False)
    time_value = Column(DateTime)
    description = Column(Text)

    dataset = relationship("Dataset")
    samples = relationship("Sample", back_populates="timepoint")


class Sample(Base):
    __tablename__ = "samples"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    sample_type = Column(Text)
    timepoint_id = Column(_FK_TYPE, ForeignKey("timepoints.id", ondelete="SET NULL"))
    meta = Column(JSON)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)

    dataset = relationship("Dataset", back_populates="samples")
    timepoint = relationship("Timepoint", back_populates="samples")
    measurements = relationship("Measurement", back_populates="sample")
    files = relationship("File", back_populates="sample")


class Feature(Base):
    __tablename__ = "features"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    feature_type = Column(String, nullable=False)
    meta = Column(JSON)

    dataset = relationship("Dataset", back_populates="features")
    measurements = relationship("Measurement", back_populates="feature")

    # One‑to‑one relationships to specialised feature tables
    gene = relationship("GeneFeature", uselist=False, back_populates="feature")
    protein = relationship("Protein", uselist=False, back_populates="feature")
    peptide = relationship("Peptide", uselist=False, back_populates="feature")
    ptm_site = relationship("PtmSite", uselist=False, back_populates="feature")


class Measurement(Base):
    __tablename__ = "measurements"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), nullable=False)
    timepoint_id = Column(_FK_TYPE, ForeignKey("timepoints.id", ondelete="SET NULL"))
    value = Column(Double, nullable=False)
    unit = Column(Text)
    measurement_type = Column(Text)
    created_at = Column(DateTime)

    sample = relationship("Sample", back_populates="measurements")
    feature = relationship("Feature", back_populates="measurements")
    timepoint = relationship("Timepoint")


class File(Base):
    __tablename__ = "files"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="SET NULL"))
    path = Column(Text, nullable=False)
    file_type = Column(Text, nullable=False)
    size_bytes = Column(BigInteger)
    checksum = Column(Text)
    created_at = Column(DateTime)
    description = Column(Text)

    dataset = relationship("Dataset", back_populates="files")
    sample = relationship("Sample", back_populates="files")
    jobs_result = relationship("Job", back_populates="result_file", uselist=False)
    job_inputs = relationship("JobInput", back_populates="file")
    job_outputs = relationship("JobOutput", back_populates="file")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="SET NULL"))
    job_type = Column(String, nullable=False)
    status = Column(String, nullable=False)
    created_at = Column(DateTime)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    result_file_id = Column(_FK_TYPE, ForeignKey("files.id", ondelete="SET NULL"))
    error_message = Column(Text)

    dataset = relationship("Dataset", back_populates="jobs")
    result_file = relationship("File", back_populates="jobs_result")
    inputs = relationship("JobInput", back_populates="job")
    outputs = relationship("JobOutput", back_populates="job")
    params = relationship("JobParam", back_populates="job")
    logs = relationship("JobLog", back_populates="job")


class JobInput(Base):
    __tablename__ = "job_inputs"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    job_id = Column(_FK_TYPE, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    file_id = Column(_FK_TYPE, ForeignKey("files.id", ondelete="CASCADE"), nullable=False)

    job = relationship("Job", back_populates="inputs")
    file = relationship("File", back_populates="job_inputs")


class JobOutput(Base):
    __tablename__ = "job_outputs"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    job_id = Column(_FK_TYPE, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    file_id = Column(_FK_TYPE, ForeignKey("files.id", ondelete="CASCADE"), nullable=False)

    job = relationship("Job", back_populates="outputs")
    file = relationship("File", back_populates="job_outputs")


class JobParam(Base):
    __tablename__ = "job_params"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    job_id = Column(_FK_TYPE, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    param_key = Column(Text, nullable=False)
    param_value = Column(Text)

    job = relationship("Job", back_populates="params")


class JobLog(Base):
    __tablename__ = "job_logs"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    job_id = Column(_FK_TYPE, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    log_timestamp = Column(DateTime)
    level = Column(Text)
    message = Column(Text)

    job = relationship("Job", back_populates="logs")


# RNA‑seq specific models
class GeneFeature(Base):
    __tablename__ = "gene_features"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    gene_symbol = Column(String)
    gene_name = Column(String)
    chromosome = Column(String)
    start_position = Column(BigInteger)
    end_position = Column(BigInteger)
    strand = Column(String)

    feature = relationship("Feature", back_populates="gene")


class ExpressionMeasurement(Base):
    __tablename__ = "expression_measurements"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    gene_feature_id = Column(_FK_TYPE, ForeignKey("gene_features.feature_id", ondelete="CASCADE"), nullable=False)
    count_value = Column(Double)
    tpm_value = Column(Double)

    sample = relationship("Sample")
    gene_feature = relationship("GeneFeature")


# Proteomics/PTM specific models
class Protein(Base):
    __tablename__ = "proteins"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    accession = Column(String)
    description = Column(Text)

    feature = relationship("Feature", back_populates="protein")
    peptides = relationship("Peptide", back_populates="protein")


class Peptide(Base):
    __tablename__ = "peptides"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    protein_feature_id = Column(_FK_TYPE, ForeignKey("proteins.feature_id", ondelete="CASCADE"))
    sequence = Column(String, nullable=False)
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
    modification = Column(String, nullable=False)

    feature = relationship("Feature", back_populates="ptm_site")
    peptide = relationship("Peptide", back_populates="ptm_sites")
    measurements = relationship("PtmMeasurement", back_populates="ptm_site")


class PtmMeasurement(Base):
    __tablename__ = "ptm_measurements"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    ptm_feature_id = Column(_FK_TYPE, ForeignKey("ptm_sites.feature_id", ondelete="CASCADE"), nullable=False)
    intensity = Column(Double, nullable=False)
    log2ratio = Column(Double)

    sample = relationship("Sample")
    ptm_site = relationship("PtmSite", back_populates="measurements")
