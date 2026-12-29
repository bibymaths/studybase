"""scrnaseq tables

Revision ID: scrnaseq_0001
Revises:
Create Date: 2026-12-30 04:08:45.430512
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "scrnaseq_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("scrnaseq",)
depends_on: str | Sequence[str] | None = "0002"


def upgrade() -> None:
    op.create_table(
        "cell_annotations",
        sa.Column(
            "sample_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("barcode", sa.Text(), nullable=True),
        sa.Column("cell_type_cl", sa.Text(), nullable=True),
        sa.Column("cell_type_label", sa.Text(), nullable=True),
        sa.Column("cluster", sa.Text(), nullable=True),
        sa.Column("n_genes", sa.Integer(), nullable=True),
        sa.Column("n_counts", sa.Integer(), nullable=True),
        sa.Column("pct_mito", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("sample_id"),
    )


def downgrade() -> None:
    op.drop_table("cell_annotations")
