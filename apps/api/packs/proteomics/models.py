"""Proteomics pack tables."""

from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Integer, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE, JSONB
from database import Base


class ProteinGroup(Base):
    """A protein group (proteins that cannot be told apart) measured as one feature."""

    __tablename__ = "protein_groups"

    feature_id = Column(FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    #: UniProt accessions in the group, e.g. ["P04637", "P04637-2"].
    accessions = Column(JSONB)
    gene_names = Column(Text)
    n_peptides = Column(Integer)
    quantification = Column(Text)  # e.g. LFQ, TMT, iTRAQ, DIA

    feature = relationship("Feature", backref=backref("protein_group", uselist=False))
