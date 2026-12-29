"""RNA-seq pack tables: genes, transcripts, expression values."""

from __future__ import annotations

from sqlalchemy import BigInteger, Column, Double, ForeignKey, Index, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE as _FK_TYPE
from coltypes import PK_TYPE as _PK_TYPE
from database import Base


class GeneFeature(Base):
    __tablename__ = "gene_features"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    gene_symbol = Column(Text)
    gene_name = Column(Text)
    chromosome = Column(Text)
    start_position = Column(BigInteger)
    end_position = Column(BigInteger)
    strand = Column(Text)

    feature = relationship("Feature", backref=backref("gene", uselist=False))
    transcripts = relationship("TranscriptFeature", back_populates="gene_feature")


class TranscriptFeature(Base):
    __tablename__ = "transcript_features"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    gene_feature_id = Column(_FK_TYPE, ForeignKey("gene_features.feature_id", ondelete="CASCADE"))
    transcript_id = Column(Text)
    transcript_name = Column(Text)
    isoform = Column(Text)

    feature = relationship("Feature", backref=backref("transcript", uselist=False))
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
