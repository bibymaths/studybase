"""Microbiome pack tables."""

from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Integer, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE
from database import Base


class TaxonFeature(Base):
    __tablename__ = "taxon_features"

    feature_id = Column(FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    ncbi_taxon_id = Column(Integer)
    rank = Column(Text)  # e.g. genus, species
    lineage = Column(Text)  # e.g. Bacteria;Bacteroidota;Bacteroidia;...
    sequence_id = Column(Text)  # ASV or OTU identifier

    feature = relationship("Feature", backref=backref("taxon", uselist=False))
