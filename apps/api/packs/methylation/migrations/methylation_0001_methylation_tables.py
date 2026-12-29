"""methylation tables

Revision ID: methylation_0001
Revises:
Create Date: 2026-12-30 04:08:49.770593
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "methylation_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("methylation",)
depends_on: str | Sequence[str] | None = "0002"


def upgrade() -> None:
    op.create_table(
        "cpg_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("probe_id", sa.Text(), nullable=True),
        sa.Column("chromosome", sa.Text(), nullable=True),
        sa.Column("position", sa.BigInteger(), nullable=True),
        sa.Column("gene_symbol", sa.Text(), nullable=True),
        sa.Column("island_relation", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )


def downgrade() -> None:
    op.drop_table("cpg_features")
