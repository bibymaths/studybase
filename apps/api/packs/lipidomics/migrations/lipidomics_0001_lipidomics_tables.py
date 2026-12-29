"""lipidomics tables

Revision ID: lipidomics_0001
Revises:
Create Date: 2026-12-30 04:08:44.092234
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "lipidomics_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("lipidomics",)
depends_on: str | Sequence[str] | None = "0002"


def upgrade() -> None:
    op.create_table(
        "lipid_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("lipid_maps_id", sa.Text(), nullable=True),
        sa.Column("swisslipids_id", sa.Text(), nullable=True),
        sa.Column("lipid_class", sa.Text(), nullable=True),
        sa.Column("shorthand", sa.Text(), nullable=True),
        sa.Column("mz", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )


def downgrade() -> None:
    op.drop_table("lipid_features")
