"""variants tables

Revision ID: variants_0001
Revises:
Create Date: 2026-12-30 04:08:46.853075
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "variants_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("variants",)
depends_on: str | Sequence[str] | None = "0002"


def upgrade() -> None:
    op.create_table(
        "variant_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("chromosome", sa.Text(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("ref", sa.Text(), nullable=False),
        sa.Column("alt", sa.Text(), nullable=False),
        sa.Column("rsid", sa.Text(), nullable=True),
        sa.Column("gene_symbol", sa.Text(), nullable=True),
        sa.Column("consequence", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    with op.batch_alter_table("variant_features", schema=None) as batch_op:
        batch_op.create_index(
            "idx_variant_features_locus", ["chromosome", "position"], unique=False
        )

    op.create_table(
        "genotype_calls",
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
            "variant_feature_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column("genotype", sa.Text(), nullable=False),
        sa.Column("depth", sa.Integer(), nullable=True),
        sa.Column("quality", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["variant_feature_id"], ["variant_features.feature_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("genotype_calls", schema=None) as batch_op:
        batch_op.create_index("idx_genotype_calls_variant", ["variant_feature_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("genotype_calls", schema=None) as batch_op:
        batch_op.drop_index("idx_genotype_calls_variant")

    op.drop_table("genotype_calls")
    with op.batch_alter_table("variant_features", schema=None) as batch_op:
        batch_op.drop_index("idx_variant_features_locus")

    op.drop_table("variant_features")
