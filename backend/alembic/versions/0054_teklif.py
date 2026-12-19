"""teklif modulu: teklifler, teklif_satirlari, teklif_sayaclari (RLS)

Revision ID: 0054_teklif
Revises: 0051_performans_rls
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0054_teklif"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TEKLIFLER = "teklifler"
SATIRLAR = "teklif_satirlari"
SAYACLAR = "teklif_sayaclari"
TABLOLAR = (TEKLIFLER, SATIRLAR, SAYACLAR)


def _tenant_kolonu() -> sa.Column:
    return sa.Column(
        "tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        TEKLIFLER,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("no", sa.String(32), nullable=False),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("gecerlilik_tarihi", sa.Date, nullable=True),
        sa.Column("durum", sa.String(16), nullable=False, server_default="taslak"),
        sa.Column("para_birimi", sa.String(3), nullable=False, server_default="TRY"),
        sa.Column("notlar", sa.Text, nullable=True),
        sa.Column("ara_toplam", sa.Numeric(19, 4), nullable=False, server_default="0"),
        sa.Column("iskonto_toplam", sa.Numeric(19, 4), nullable=False, server_default="0"),
        sa.Column("kdv_toplam", sa.Numeric(19, 4), nullable=False, server_default="0"),
        sa.Column("genel_toplam", sa.Numeric(19, 4), nullable=False, server_default="0"),
        sa.Column("fatura_id", UUID, sa.ForeignKey("faturalar.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("olusturan_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("alici_bilgi", postgresql.JSONB, nullable=True),
        sa.Column("satici_bilgi", postgresql.JSONB, nullable=True),
        sa.UniqueConstraint("tenant_id", "no", name="uq_teklifler_tenant_no"),
        sa.CheckConstraint(
            "durum IN ('taslak','gonderildi','kabul','ret','faturalandi','iptal')",
            name="ck_teklifler_durum",
        ),
    )
    op.create_index("ix_teklifler_tenant_id", TEKLIFLER, ["tenant_id"])
    op.create_index("ix_teklifler_cari_id", TEKLIFLER, ["cari_id"])
    op.create_index("ix_teklifler_fatura_id", TEKLIFLER, ["fatura_id"])
    op.create_index("ix_teklifler_olusturan_user_id", TEKLIFLER, ["olusturan_user_id"])
    op.create_index("ix_teklifler_tenant_durum_tarih", TEKLIFLER, ["tenant_id", "durum", "tarih"])
    op.create_index("ix_teklifler_tenant_created_id", TEKLIFLER, ["tenant_id", "created_at", "id"])

    op.create_table(
        SATIRLAR,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("teklif_id", UUID, sa.ForeignKey("teklifler.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sira", sa.Integer, nullable=False, server_default="0"),
        sa.Column("urun_id", UUID, nullable=True),
        sa.Column("aciklama", sa.Text, nullable=True),
        sa.Column("miktar", sa.Numeric(19, 4), nullable=False),
        sa.Column("birim", sa.String(16), nullable=False),
        sa.Column("birim_fiyat", sa.Numeric(19, 4), nullable=False),
        sa.Column("iskonto_orani", sa.Numeric(19, 4), nullable=True),
        sa.Column("kdv_orani", sa.Integer, nullable=False),
        sa.Column("brut_tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("iskonto_tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("matrah", sa.Numeric(19, 4), nullable=False),
        sa.Column("kdv_tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("toplam", sa.Numeric(19, 4), nullable=False),
    )
    op.create_index("ix_teklif_satirlari_tenant_id", SATIRLAR, ["tenant_id"])
    op.create_index("ix_teklif_satirlari_teklif_id", SATIRLAR, ["teklif_id"])

    op.create_table(
        SAYACLAR,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("yil", sa.Integer, nullable=False),
        sa.Column("son_no", sa.Integer, nullable=False, server_default="0"),
        sa.UniqueConstraint("tenant_id", "yil", name="uq_teklif_sayaclari"),
    )
    op.create_index("ix_teklif_sayaclari_tenant_id", SAYACLAR, ["tenant_id"])

    for tablo in TABLOLAR:
        for stmt in enable_rls_sql(tablo):
            op.execute(stmt)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tablo} TO app_rw")


def downgrade() -> None:
    for tablo in reversed(TABLOLAR):
        for stmt in disable_rls_sql(tablo):
            op.execute(stmt)
    op.drop_table(SAYACLAR)
    op.drop_table(SATIRLAR)
    op.drop_table(TEKLIFLER)
