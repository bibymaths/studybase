"""metabolomics tables

Revision ID: metabolomics_0001
Revises:
Create Date: 2026-12-30 04:08:42.760363
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "metabolomics_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("metabolomics",)
depends_on: str | Sequence[str] | None = "0002"


def upgrade() -> None:
    op.create_table(
        "metabolite_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("hmdb_id", sa.Text(), nullable=True),
        sa.Column("chebi_id", sa.Text(), nullable=True),
        sa.Column("kegg_id", sa.Text(), nullable=True),
        sa.Column("inchikey", sa.Text(), nullable=True),
        sa.Column("formula", sa.Text(), nullable=True),
        sa.Column("mz", sa.Double(), nullable=True),
        sa.Column("retention_time", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )


def downgrade() -> None:
    op.drop_table("metabolite_features")
