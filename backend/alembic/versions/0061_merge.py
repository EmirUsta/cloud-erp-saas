"""merge oturumlar, urun_tip_barkod, teklif, perakende, isler, odeme_bildirimi, hatirlatma_tahsilat, negatif_stok, efatura_entegrator

Revision ID: 0061_merge
Revises: 0052_oturumlar, 0053_urun_tip_barkod, 0054_teklif, 0055_perakende, 0056_isler, 0057_odeme_bildirimi, 0058_hatirlatma_tahsilat, 0059_negatif_stok, 0060_efatura_entegrator
Create Date: 2026-10-13
"""
from __future__ import annotations

revision = "0061_merge"
down_revision = (
    "0052_oturumlar",
    "0053_urun_tip_barkod",
    "0054_teklif",
    "0055_perakende",
    "0056_isler",
    "0057_odeme_bildirimi",
    "0058_hatirlatma_tahsilat",
    "0059_negatif_stok",
    "0060_efatura_entegrator",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
