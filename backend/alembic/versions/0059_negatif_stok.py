"""firma ayari: negatif stok izni

Revision ID: 0059_negatif_stok
Revises: 0051_performans_rls
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0059_negatif_stok"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None

TABLO = "firma_profili"


def upgrade() -> None:
    op.add_column(
        TABLO,
        sa.Column("negatif_stok_izni", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column(TABLO, "negatif_stok_izni")
