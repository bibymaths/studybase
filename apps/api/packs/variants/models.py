"""Genomic variants pack tables."""

from __future__ import annotations

from sqlalchemy import BigInteger, Column, Double, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE, PK_TYPE
from database import Base


class VariantFeature(Base):
    __tablename__ = "variant_features"

    feature_id = Column(FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    chromosome = Column(Text, nullable=False)
    position = Column(BigInteger, nullable=False)
    ref = Column(Text, nullable=False)
    alt = Column(Text, nullable=False)
    rsid = Column(Text)
    gene_symbol = Column(Text)
    consequence = Column(Text)  # e.g. missense_variant (Sequence Ontology term name)

    feature = relationship("Feature", backref=backref("variant", uselist=False))

    __table_args__ = (Index("idx_variant_features_locus", "chromosome", "position"),)


class GenotypeCall(Base):
    """The genotype of one sample at one variant, as called (e.g. 0/1, 1|1, ./.)."""

    __tablename__ = "genotype_calls"

    id = Column(PK_TYPE, primary_key=True, autoincrement=True)
    sample_id = Column(FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    variant_feature_id = Column(
        FK_TYPE, ForeignKey("variant_features.feature_id", ondelete="CASCADE"), nullable=False
    )
    genotype = Column(Text, nullable=False)
    depth = Column(Integer)
    quality = Column(Double)

    __table_args__ = (Index("idx_genotype_calls_variant", "variant_feature_id"),)
