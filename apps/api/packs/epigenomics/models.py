"""Epigenomics (peaks) pack tables."""

from __future__ import annotations

from sqlalchemy import BigInteger, Column, ForeignKey, Index, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE
from database import Base


class RegionFeature(Base):
    """A genomic region (peak) measured as one feature."""

    __tablename__ = "region_features"

    feature_id = Column(FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    chromosome = Column(Text, nullable=False)
    start = Column(BigInteger, nullable=False)
    end = Column(BigInteger, nullable=False)
    strand = Column(Text)
    assay = Column(Text)  # e.g. chip_seq, atac_seq, cut_and_run
    target = Column(Text)  # e.g. H3K27ac, CTCF
    nearest_gene = Column(Text)

    feature = relationship("Feature", backref=backref("region", uselist=False))

    __table_args__ = (Index("idx_region_features_locus", "chromosome", "start"),)
