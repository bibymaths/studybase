"""drop the hard-coded modality and feature-type checks

Which modalities and feature types exist now depends on the packs switched on
(packkit.py); ingest checks them against the registry, so the database no
longer fixes them to the three original data types.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("datasets") as batch_op:
        batch_op.drop_constraint("datasets_modality_check", type_="check")
    with op.batch_alter_table("features") as batch_op:
        batch_op.drop_constraint("features_feature_type_check", type_="check")
    _keep_name_index()


def downgrade() -> None:
    with op.batch_alter_table("features") as batch_op:
        batch_op.create_check_constraint(
            "features_feature_type_check",
            "feature_type IN ('gene','transcript','protein','peptide','ptm_site','custom')",
        )
    _keep_name_index()
    with op.batch_alter_table("datasets") as batch_op:
        batch_op.create_check_constraint(
            "datasets_modality_check", "modality IN ('rna_seq','ptm','time_series')"
        )


def _keep_name_index() -> None:
    # On SQLite, batch mode rebuilds the table and cannot carry over expression
    # indexes, so idx_features_name_lower would be lost; create it again.
    op.execute("CREATE INDEX IF NOT EXISTS idx_features_name_lower ON features (lower(name))")
