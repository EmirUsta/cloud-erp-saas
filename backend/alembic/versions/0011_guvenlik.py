"""guvenlik: token_version, davet kodu

Revision ID: 0011_guvenlik
Revises: 0010_merge
Create Date: 2026-10-08
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011_guvenlik"
down_revision = "0010_merge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("users", "musavirler"):
        op.add_column(
            table,
            sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
        )
    op.add_column("musavir_firmalar", sa.Column("kod_hash", sa.String(64)))
    op.add_column("musavir_firmalar", sa.Column("kod_son_kullanma", sa.DateTime(timezone=True)))
    op.create_index("ix_musavir_firmalar_kod_hash", "musavir_firmalar", ["kod_hash"])


def downgrade() -> None:
    op.drop_index("ix_musavir_firmalar_kod_hash", "musavir_firmalar")
    op.drop_column("musavir_firmalar", "kod_son_kullanma")
    op.drop_column("musavir_firmalar", "kod_hash")
    op.drop_column("musavirler", "token_version")
    op.drop_column("users", "token_version")
