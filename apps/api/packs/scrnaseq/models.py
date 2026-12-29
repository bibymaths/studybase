"""Single-cell RNA-seq pack tables."""

from __future__ import annotations

from sqlalchemy import Column, Double, ForeignKey, Integer, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE
from database import Base


class CellAnnotation(Base):
    """One cell (a core sample) of a single-cell dataset."""

    __tablename__ = "cell_annotations"

    sample_id = Column(FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), primary_key=True)
    barcode = Column(Text)
    cell_type_cl = Column(Text)  # Cell Ontology term, e.g. CL:0000236
    cell_type_label = Column(Text)
    cluster = Column(Text)
    n_genes = Column(Integer)
    n_counts = Column(Integer)
    pct_mito = Column(Double)

    sample = relationship("Sample", backref=backref("cell", uselist=False))
