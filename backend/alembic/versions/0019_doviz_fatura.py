"""doviz_fatura: faturalara kur ve TL karsiliklari (baslik + satir)

Revision ID: 0019_doviz_fatura
Revises: 0018_doviz
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019_doviz_fatura"
down_revision = "0018_doviz"
branch_labels = None
depends_on = None

KUR_KAYNAK_CHECK = "kur_kaynak IS NULL OR kur_kaynak IN ('firma','tcmb','sabit','elle')"


def upgrade() -> None:
    op.add_column("faturalar", sa.Column("kur", sa.Numeric(19, 6), nullable=True))
    op.add_column("faturalar", sa.Column("kur_kaynak", sa.String(16), nullable=True))
    op.add_column("faturalar", sa.Column("kur_tarihi", sa.Date, nullable=True))
    op.add_column("faturalar", sa.Column("matrah_tl", sa.Numeric(19, 4), nullable=True))
    op.add_column("faturalar", sa.Column("kdv_toplam_tl", sa.Numeric(19, 4), nullable=True))
    op.add_column("faturalar", sa.Column("tevkifat_toplam_tl", sa.Numeric(19, 4), nullable=True))
    op.add_column("faturalar", sa.Column("genel_toplam_tl", sa.Numeric(19, 4), nullable=True))
    op.create_check_constraint("ck_faturalar_kur_kaynak", "faturalar", KUR_KAYNAK_CHECK)

    op.add_column("fatura_satirlari", sa.Column("matrah_tl", sa.Numeric(19, 4), nullable=True))
    op.add_column("fatura_satirlari", sa.Column("kdv_tl", sa.Numeric(19, 4), nullable=True))
    op.add_column("fatura_satirlari", sa.Column("tevkifat_tl", sa.Numeric(19, 4), nullable=True))

    op.execute(
        """
        UPDATE fatura_satirlari s
        SET matrah_tl = s.matrah, kdv_tl = s.kdv_tutar, tevkifat_tl = s.tevkifat_tutar
        FROM faturalar f
        WHERE f.id = s.fatura_id AND f.para_birimi = 'TRY'
        """
    )
    op.execute(
        """
        UPDATE faturalar
        SET kur = 1,
            kur_kaynak = 'sabit',
            kur_tarihi = tarih,
            matrah_tl = matrah,
            kdv_toplam_tl = kdv_toplam,
            tevkifat_toplam_tl = tevkifat_toplam,
            genel_toplam_tl = genel_toplam
        WHERE para_birimi = 'TRY'
        """
    )


def downgrade() -> None:
    op.drop_column("fatura_satirlari", "tevkifat_tl")
    op.drop_column("fatura_satirlari", "kdv_tl")
    op.drop_column("fatura_satirlari", "matrah_tl")

    op.drop_constraint("ck_faturalar_kur_kaynak", "faturalar", type_="check")
    op.drop_column("faturalar", "genel_toplam_tl")
    op.drop_column("faturalar", "tevkifat_toplam_tl")
    op.drop_column("faturalar", "kdv_toplam_tl")
    op.drop_column("faturalar", "matrah_tl")
    op.drop_column("faturalar", "kur_tarihi")
    op.drop_column("faturalar", "kur_kaynak")
    op.drop_column("faturalar", "kur")
