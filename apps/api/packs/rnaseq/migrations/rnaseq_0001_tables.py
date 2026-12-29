"""RNA-seq pack tables (moved out of the core baseline unchanged)

Revision ID: rnaseq_0001
Revises:
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "rnaseq_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("rnaseq",)
depends_on: str | Sequence[str] | None = "0001"


def upgrade() -> None:
    op.create_table(
        "gene_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("gene_symbol", sa.Text(), nullable=True),
        sa.Column("gene_name", sa.Text(), nullable=True),
        sa.Column("chromosome", sa.Text(), nullable=True),
        sa.Column("start_position", sa.BigInteger(), nullable=True),
        sa.Column("end_position", sa.BigInteger(), nullable=True),
        sa.Column("strand", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("feature_id"),
    )
    op.create_table(
        "expression_measurements",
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
            "gene_feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column("count_value", sa.Double(), nullable=True),
        sa.Column("tpm_value", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(
            ["gene_feature_id"], ["gene_features.feature_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["sample_id"], ["samples.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("expression_measurements", schema=None) as batch_op:
        batch_op.create_index("idx_expression_measurements_gene", ["gene_feature_id"], unique=False)
    op.create_table(
        "transcript_features",
        sa.Column(
            "feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False
        ),
        sa.Column(
            "gene_feature_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True
        ),
        sa.Column("transcript_id", sa.Text(), nullable=True),
        sa.Column("transcript_name", sa.Text(), nullable=True),
        sa.Column("isoform", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["feature_id"], ["features.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["gene_feature_id"], ["gene_features.feature_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("feature_id"),
    )


def downgrade() -> None:
    op.drop_table("transcript_features")
    with op.batch_alter_table("expression_measurements", schema=None) as batch_op:
        batch_op.drop_index("idx_expression_measurements_gene")
    op.drop_table("expression_measurements")
    op.drop_table("gene_features")
