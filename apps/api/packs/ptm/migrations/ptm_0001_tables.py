"""PTM pack tables (moved out of the core baseline unchanged)

Revision ID: ptm_0001
Revises:
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "ptm_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("ptm",)
depends_on: str | Sequence[str] | None = "0001"


def upgrade() -> None:
    op.create_table(
        "proteins",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("accession", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "peptides",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "protein_feature_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column("sequence", sa.Text(), nullable=False),
        sa.Column("start_position", sa.Integer(), nullable=True),
        sa.Column("end_position", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["protein_feature_id"], ["proteins.feature_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "ptm_sites",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "peptide_feature_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column("site_position", sa.Integer(), nullable=False),
        sa.Column("modification", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["peptide_feature_id"], ["peptides.feature_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "ptm_measurements",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "sample_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "ptm_feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("intensity", sa.Double(), nullable=False),
        sa.Column("log2ratio", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["ptm_feature_id"], ["ptm_sites.feature_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("ptm_measurements", schema=None) as batch_op:
        batch_op.create_index("idx_ptm_measurements_ptm", ["ptm_feature_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("ptm_measurements", schema=None) as batch_op:
        batch_op.drop_index("idx_ptm_measurements_ptm")
    op.drop_table("ptm_measurements")
    op.drop_table("ptm_sites")
    op.drop_table("peptides")
    op.drop_table("proteins")
