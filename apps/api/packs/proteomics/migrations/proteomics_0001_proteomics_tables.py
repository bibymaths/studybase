"""proteomics tables

Revision ID: proteomics_0001
Revises:
Create Date: 2026-12-30 04:08:41.436200
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "proteomics_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("proteomics",)
depends_on: str | Sequence[str] | None = "0002"


def upgrade() -> None:
    op.create_table(
        "protein_groups",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "accessions",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()).with_variant(
                sa.JSON(none_as_null=True), "sqlite"
            ),
            nullable=True,
        ),
        sa.Column("gene_names", sa.Text(), nullable=True),
        sa.Column("n_peptides", sa.Integer(), nullable=True),
        sa.Column("quantification", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )


def downgrade() -> None:
    op.drop_table("protein_groups")
