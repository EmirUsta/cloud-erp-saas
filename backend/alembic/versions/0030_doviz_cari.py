"""doviz_cari: cari hareketlerine ve kasa hareketlerine doviz boyutu

Revision ID: 0030_doviz_cari
Revises: 0028_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0030_doviz_cari"
down_revision = "0028_merge"
branch_labels = None
depends_on = None

PARA_BIRIMI_CHECK = "para_birimi ~ '^[A-Z]{3}$'"


def upgrade() -> None:
    op.add_column(
        "cari_hareketler",
        sa.Column("para_birimi", sa.String(3), nullable=False, server_default="TRY"),
    )
    op.add_column("cari_hareketler", sa.Column("doviz_tutar", sa.Numeric(19, 4), nullable=True))
    op.add_column("cari_hareketler", sa.Column("kur", sa.Numeric(19, 6), nullable=True))
    op.create_check_constraint("ck_cari_hareketler_para_birimi", "cari_hareketler", PARA_BIRIMI_CHECK)
    op.create_check_constraint(
        "ck_cari_hareketler_doviz_tutar",
        "cari_hareketler",
        "doviz_tutar IS NULL OR doviz_tutar > 0",
    )
    op.create_check_constraint("ck_cari_hareketler_kur", "cari_hareketler", "kur IS NULL OR kur > 0")

    op.add_column("kasa_hareketler", sa.Column("kur", sa.Numeric(19, 6), nullable=True))
    op.add_column("kasa_hareketler", sa.Column("tutar_tl", sa.Numeric(19, 4), nullable=True))
    op.create_check_constraint("ck_kasa_hareketler_kur", "kasa_hareketler", "kur IS NULL OR kur > 0")
    op.create_check_constraint(
        "ck_kasa_hareketler_tutar_tl", "kasa_hareketler", "tutar_tl IS NULL OR tutar_tl > 0"
    )

    op.execute("UPDATE cari_hareketler SET doviz_tutar = tutar, kur = 1")
    op.execute(
        """
        UPDATE cari_hareketler ch
        SET para_birimi = f.para_birimi, doviz_tutar = f.genel_toplam, kur = f.kur
        FROM faturalar f
        WHERE ch.kaynak_tip IN ('fatura', 'fatura_iptal')
          AND ch.kaynak_id = f.id
          AND f.para_birimi <> 'TRY'
          AND f.kur IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE kasa_hareketler
        SET kur = 1, tutar_tl = tutar
        FROM kasa_hesaplar h
        WHERE h.id = kasa_hareketler.hesap_id AND h.para_birimi = 'TRY'
        """
    )


def downgrade() -> None:
    op.drop_constraint("ck_kasa_hareketler_tutar_tl", "kasa_hareketler", type_="check")
    op.drop_constraint("ck_kasa_hareketler_kur", "kasa_hareketler", type_="check")
    op.drop_column("kasa_hareketler", "tutar_tl")
    op.drop_column("kasa_hareketler", "kur")

    op.drop_constraint("ck_cari_hareketler_kur", "cari_hareketler", type_="check")
    op.drop_constraint("ck_cari_hareketler_doviz_tutar", "cari_hareketler", type_="check")
    op.drop_constraint("ck_cari_hareketler_para_birimi", "cari_hareketler", type_="check")
    op.drop_column("cari_hareketler", "kur")
    op.drop_column("cari_hareketler", "doviz_tutar")
    op.drop_column("cari_hareketler", "para_birimi")
