"""DNA methylation pack tables."""

from __future__ import annotations

from sqlalchemy import BigInteger, Column, ForeignKey, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE
from database import Base


class CpgFeature(Base):
    __tablename__ = "cpg_features"

    feature_id = Column(FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    probe_id = Column(Text)  # array probe, e.g. cg00000029
    chromosome = Column(Text)
    position = Column(BigInteger)
    gene_symbol = Column(Text)
    island_relation = Column(Text)  # island, shore, shelf, open_sea

    feature = relationship("Feature", backref=backref("cpg", uselist=False))
