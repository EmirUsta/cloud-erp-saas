"""gib alanlari: firma ad/soyad/posta kodu, cari posta kodu, irsaliye sofor TCKN ve teslimat adresi

Revision ID: 0037_gib_alanlari
Revises: 0035_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0037_gib_alanlari"
down_revision = "0035_merge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cariler", sa.Column("posta_kodu", sa.String(5), nullable=True))
    op.add_column("firma_profili", sa.Column("ad", sa.String(64), nullable=True))
    op.add_column("firma_profili", sa.Column("soyad", sa.String(64), nullable=True))
    op.add_column("firma_profili", sa.Column("posta_kodu", sa.String(5), nullable=True))
    op.add_column("irsaliyeler", sa.Column("sofor_tckn", sa.String(11), nullable=True))
    op.add_column("irsaliyeler", sa.Column("teslimat_adres", sa.Text, nullable=True))
    op.add_column("irsaliyeler", sa.Column("teslimat_il", sa.String(64), nullable=True))
    op.add_column("irsaliyeler", sa.Column("teslimat_ilce", sa.String(64), nullable=True))
    op.add_column("irsaliyeler", sa.Column("teslimat_posta_kodu", sa.String(5), nullable=True))


def downgrade() -> None:
    op.drop_column("irsaliyeler", "teslimat_posta_kodu")
    op.drop_column("irsaliyeler", "teslimat_ilce")
    op.drop_column("irsaliyeler", "teslimat_il")
    op.drop_column("irsaliyeler", "teslimat_adres")
    op.drop_column("irsaliyeler", "sofor_tckn")
    op.drop_column("firma_profili", "posta_kodu")
    op.drop_column("firma_profili", "soyad")
    op.drop_column("firma_profili", "ad")
    op.drop_column("cariler", "posta_kodu")
