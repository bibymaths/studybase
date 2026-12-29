"""epigenomics tables

Revision ID: epigenomics_0001
Revises:
Create Date: 2026-12-30 04:08:48.292119
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "epigenomics_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("epigenomics",)
depends_on: str | Sequence[str] | None = "0002"


def upgrade() -> None:
    op.create_table(
        "region_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("chromosome", sa.Text(), nullable=False),
        sa.Column("start", sa.BigInteger(), nullable=False),
        sa.Column("end", sa.BigInteger(), nullable=False),
        sa.Column("strand", sa.Text(), nullable=True),
        sa.Column("assay", sa.Text(), nullable=True),
        sa.Column("target", sa.Text(), nullable=True),
        sa.Column("nearest_gene", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    with op.batch_alter_table("region_features", schema=None) as batch_op:
        batch_op.create_index("idx_region_features_locus", ["chromosome", "start"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("region_features", schema=None) as batch_op:
        batch_op.drop_index("idx_region_features_locus")

    op.drop_table("region_features")
