"""perakende (market kasasi): fis, satir, gun sonu, sayac, RLS; yevmiye kaynak_tip perakende

Revision ID: 0055_perakende
Revises: 0051_performans_rls
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0055_perakende"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TUTAR = sa.Numeric(19, 4)
KAYNAK_CK = "ck_yevmiye_fisleri_kaynak_tip"
ESKI_KAYNAK = "kaynak_tip IN ('fatura','tahsilat','odeme','manuel','acilis','iptal','cek','kur_farki')"
YENI_KAYNAK = (
    "kaynak_tip IN ('fatura','tahsilat','odeme','manuel','acilis','iptal','cek','kur_farki',"
    "'perakende','perakende_iade')"
)
TABLOLAR = ("perakende_fisler", "perakende_satirlar", "gun_sonu", "perakende_sayaclar")


def _rls_ve_yetki(tablo: str) -> None:
    for stmt in enable_rls_sql(tablo):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {tablo} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tablo} TO app_rw")


def _tenant_fk() -> sa.Column:
    return sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)


def _created_at() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "perakende_fisler",
        sa.Column("id", UUID, primary_key=True),
        _tenant_fk(),
        _created_at(),
        sa.Column("istemci_id", UUID, nullable=False),
        sa.Column("no", sa.String(32), nullable=False),
        sa.Column("kasa_oturum_id", UUID, nullable=True),
        sa.Column("depo_id", UUID, sa.ForeignKey("depolar.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tarih", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("durum", sa.String(8), nullable=False),
        sa.Column("toplam_kdv_dahil", TUTAR, nullable=False),
        sa.Column("kdv_toplam", TUTAR, nullable=False),
        sa.Column("matrah_toplam", TUTAR, nullable=False),
        sa.Column("nakit", TUTAR, nullable=False),
        sa.Column("kart", TUTAR, nullable=False),
        sa.Column("para_ustu", TUTAR, nullable=False),
        sa.Column("nakit_hesap_id", UUID, sa.ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("kart_hesap_id", UUID, sa.ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT"), nullable=True),
        sa.Column(
            "iade_edilen_fis_id",
            UUID,
            sa.ForeignKey("perakende_fisler.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("olusturan_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("tenant_id", "istemci_id", name="uq_perakende_fisler_tenant_istemci"),
        sa.UniqueConstraint("tenant_id", "no", name="uq_perakende_fisler_tenant_no"),
        sa.CheckConstraint("durum IN ('tamam','iade')", name="ck_perakende_fisler_durum"),
        sa.CheckConstraint(
            "toplam_kdv_dahil >= 0 AND kdv_toplam >= 0 AND matrah_toplam >= 0 "
            "AND nakit >= 0 AND kart >= 0 AND para_ustu >= 0",
            name="ck_perakende_fisler_tutar",
        ),
    )
    op.create_index("ix_perakende_fisler_tenant_id", "perakende_fisler", ["tenant_id"])
    op.create_index("ix_perakende_fisler_tenant_tarih", "perakende_fisler", ["tenant_id", "tarih"])
    op.create_index(
        "uq_perakende_fisler_iade_edilen",
        "perakende_fisler",
        ["iade_edilen_fis_id"],
        unique=True,
        postgresql_where=sa.text("iade_edilen_fis_id IS NOT NULL"),
    )

    op.create_table(
        "perakende_satirlar",
        sa.Column("id", UUID, primary_key=True),
        _tenant_fk(),
        _created_at(),
        sa.Column("fis_id", UUID, sa.ForeignKey("perakende_fisler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sira", sa.Integer, nullable=False),
        sa.Column("urun_id", UUID, sa.ForeignKey("urunler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ad", sa.String(255), nullable=False),
        sa.Column("barkod", sa.String(64), nullable=True),
        sa.Column("miktar", TUTAR, nullable=False),
        sa.Column("birim_fiyat_kdv_dahil", TUTAR, nullable=False),
        sa.Column("kdv_orani", sa.Integer, nullable=False),
        sa.Column("matrah", TUTAR, nullable=False),
        sa.Column("kdv", TUTAR, nullable=False),
        sa.Column("tutar_kdv_dahil", TUTAR, nullable=False),
        sa.CheckConstraint("kdv_orani IN (0,1,10,20)", name="ck_perakende_satirlar_kdv_orani"),
        sa.CheckConstraint("miktar > 0", name="ck_perakende_satirlar_miktar"),
        sa.CheckConstraint(
            "birim_fiyat_kdv_dahil >= 0 AND matrah >= 0 AND kdv >= 0 AND tutar_kdv_dahil >= 0",
            name="ck_perakende_satirlar_tutar",
        ),
    )
    op.create_index("ix_perakende_satirlar_tenant_id", "perakende_satirlar", ["tenant_id"])
    op.create_index("ix_perakende_satirlar_fis_id", "perakende_satirlar", ["fis_id"])

    op.create_table(
        "gun_sonu",
        sa.Column("id", UUID, primary_key=True),
        _tenant_fk(),
        _created_at(),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("z_no", sa.Text, nullable=False),
        sa.Column("z_toplam", TUTAR, nullable=False),
        sa.Column("z_kdv", TUTAR, nullable=True),
        sa.Column("sistem_toplam", TUTAR, nullable=False),
        sa.Column("fark", TUTAR, nullable=False),
        sa.Column("nakit_sayim", TUTAR, nullable=True),
        sa.Column("aciklama", sa.Text, nullable=True),
        sa.Column("olusturan_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("tenant_id", "tarih", name="uq_gun_sonu_tenant_tarih"),
    )
    op.create_index("ix_gun_sonu_tenant_id", "gun_sonu", ["tenant_id"])

    op.create_table(
        "perakende_sayaclar",
        sa.Column("id", UUID, primary_key=True),
        _tenant_fk(),
        _created_at(),
        sa.Column("yil", sa.Integer, nullable=False),
        sa.Column("son_no", sa.Integer, nullable=False, server_default="0"),
        sa.UniqueConstraint("tenant_id", "yil", name="uq_perakende_sayaclar_tenant_yil"),
    )
    op.create_index("ix_perakende_sayaclar_tenant_id", "perakende_sayaclar", ["tenant_id"])

    for tablo in TABLOLAR:
        _rls_ve_yetki(tablo)

    op.drop_constraint(KAYNAK_CK, "yevmiye_fisleri", type_="check")
    op.create_check_constraint(KAYNAK_CK, "yevmiye_fisleri", YENI_KAYNAK)


def downgrade() -> None:
    op.execute("UPDATE yevmiye_fisleri SET kaynak_tip = 'manuel' WHERE kaynak_tip IN ('perakende','perakende_iade')")
    op.drop_constraint(KAYNAK_CK, "yevmiye_fisleri", type_="check")
    op.create_check_constraint(KAYNAK_CK, "yevmiye_fisleri", ESKI_KAYNAK)

    for tablo in ("perakende_satirlar", "perakende_fisler", "gun_sonu", "perakende_sayaclar"):
        for stmt in disable_rls_sql(tablo):
            op.execute(stmt)
    op.drop_table("perakende_satirlar")
    op.drop_table("perakende_fisler")
    op.drop_table("gun_sonu")
    op.drop_table("perakende_sayaclar")
