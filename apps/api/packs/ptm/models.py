"""PTM pack tables: proteins, peptides, modification sites, intensities."""

from __future__ import annotations

from sqlalchemy import Column, Double, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE as _FK_TYPE
from coltypes import PK_TYPE as _PK_TYPE
from database import Base


class Protein(Base):
    __tablename__ = "proteins"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    accession = Column(Text)
    description = Column(Text)

    feature = relationship("Feature", backref=backref("protein", uselist=False))
    peptides = relationship("Peptide", back_populates="protein")


class Peptide(Base):
    __tablename__ = "peptides"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    protein_feature_id = Column(_FK_TYPE, ForeignKey("proteins.feature_id", ondelete="CASCADE"))
    sequence = Column(Text, nullable=False)
    start_position = Column(Integer)
    end_position = Column(Integer)

    feature = relationship("Feature", backref=backref("peptide", uselist=False))
    protein = relationship("Protein", back_populates="peptides")
    ptm_sites = relationship("PtmSite", back_populates="peptide")


class PtmSite(Base):
    __tablename__ = "ptm_sites"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    peptide_feature_id = Column(_FK_TYPE, ForeignKey("peptides.feature_id", ondelete="CASCADE"))
    site_position = Column(Integer, nullable=False)
    modification = Column(Text, nullable=False)

    feature = relationship("Feature", backref=backref("ptm_site", uselist=False))
    peptide = relationship("Peptide", back_populates="ptm_sites")
    measurements = relationship("PtmMeasurement", back_populates="ptm_site")


class PtmMeasurement(Base):
    __tablename__ = "ptm_measurements"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True)
    sample_id = Column(_FK_TYPE, ForeignKey("samples.id", ondelete="CASCADE"), nullable=False)
    ptm_feature_id = Column(
        _FK_TYPE, ForeignKey("ptm_sites.feature_id", ondelete="CASCADE"), nullable=False
    )
    intensity = Column(Double, nullable=False)
    log2ratio = Column(Double)

    sample = relationship("Sample")
    ptm_site = relationship("PtmSite", back_populates="measurements")

    __table_args__ = (Index("idx_ptm_measurements_ptm", "ptm_feature_id"),)
