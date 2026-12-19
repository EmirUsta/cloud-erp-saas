"""merge denetim, doviz_cari, musavir_sertlestirme, gelen_fatura, abonelik

Revision ID: 0035_merge
Revises: 0029_denetim, 0030_doviz_cari, 0031_musavir_sertlestirme, 0032_gelen_fatura, 0034_abonelik
Create Date: 2026-10-09
"""
from __future__ import annotations

revision = "0035_merge"
down_revision = (
    "0029_denetim",
    "0030_doviz_cari",
    "0031_musavir_sertlestirme",
    "0032_gelen_fatura",
    "0034_abonelik",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
