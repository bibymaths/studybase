"""microbiome tables

Revision ID: microbiome_0001
Revises:
Create Date: 2026-12-30 04:08:51.214566
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "microbiome_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("microbiome",)
depends_on: str | Sequence[str] | None = "0002"


def upgrade() -> None:
    op.create_table(
        "taxon_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("ncbi_taxon_id", sa.Integer(), nullable=True),
        sa.Column("rank", sa.Text(), nullable=True),
        sa.Column("lineage", sa.Text(), nullable=True),
        sa.Column("sequence_id", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )


def downgrade() -> None:
    op.drop_table("taxon_features")
