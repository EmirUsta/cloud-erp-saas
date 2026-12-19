"""gib uyum: cari adres alanlari, fatura satir tevkifat/istisna kodlari

Revision ID: 0007_gib_uyum
Revises: 0006_efatura
Create Date: 2026-10-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_gib_uyum"
down_revision = "0006_efatura"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cariler", sa.Column("adres", sa.Text))
    op.add_column("cariler", sa.Column("il", sa.String(64)))
    op.add_column("cariler", sa.Column("ilce", sa.String(64)))
    op.add_column("cariler", sa.Column("vergi_dairesi", sa.String(128)))
    op.add_column("cariler", sa.Column("ulke", sa.String(64), nullable=False, server_default="Türkiye"))
    op.add_column("fatura_satirlari", sa.Column("tevkifat_kodu", sa.String(3)))
    op.add_column("fatura_satirlari", sa.Column("istisna_kodu", sa.String(3)))
    op.add_column("fatura_satirlari", sa.Column("istisna_sebebi", sa.String(255)))


def downgrade() -> None:
    for col in ("istisna_sebebi", "istisna_kodu", "tevkifat_kodu"):
        op.drop_column("fatura_satirlari", col)
    for col in ("ulke", "vergi_dairesi", "ilce", "il", "adres"):
        op.drop_column("cariler", col)
