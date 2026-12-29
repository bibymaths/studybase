"""Lipidomics pack tables."""

from __future__ import annotations

from sqlalchemy import Column, Double, ForeignKey, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE
from database import Base


class LipidFeature(Base):
    __tablename__ = "lipid_features"

    feature_id = Column(FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    lipid_maps_id = Column(Text)
    swisslipids_id = Column(Text)
    lipid_class = Column(Text)  # e.g. PC, PE, TG, Cer
    shorthand = Column(Text)  # e.g. PC 34:1
    mz = Column(Double)

    feature = relationship("Feature", backref=backref("lipid", uselist=False))
