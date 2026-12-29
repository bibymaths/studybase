"""Metabolomics pack tables."""

from __future__ import annotations

from sqlalchemy import Column, Double, ForeignKey, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE
from database import Base


class MetaboliteFeature(Base):
    __tablename__ = "metabolite_features"

    feature_id = Column(FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    hmdb_id = Column(Text)
    chebi_id = Column(Text)
    kegg_id = Column(Text)
    inchikey = Column(Text)
    formula = Column(Text)
    mz = Column(Double)
    retention_time = Column(Double)

    feature = relationship("Feature", backref=backref("metabolite", uselist=False))
