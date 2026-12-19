"""pazaryeri entegrasyonu: bağlantılar, siparişler, ürün eşlemeleri, RLS

Revision ID: 0044_pazaryeri
Revises: 0040_kur_farki
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0044_pazaryeri"
down_revision = "0040_kur_farki"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
PAZARYERI_SQL = "'trendyol', 'hepsiburada', 'n11', 'amazon_tr', 'mock'"
BAGLANTI = "pazaryeri_baglantilari"
SIPARIS = "pazaryeri_siparisleri"
ESLEME = "pazaryeri_urun_eslemeleri"
TABLOLAR = (BAGLANTI, SIPARIS, ESLEME)


def _tenant_kolonu() -> sa.Column:
    return sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)


def _created_at() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        BAGLANTI,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        _created_at(),
        sa.Column("pazaryeri", sa.String(16), nullable=False),
        sa.Column("ad", sa.String(120), nullable=False),
        sa.Column("api_anahtar_son4", sa.String(4), nullable=True),
        sa.Column("api_bilgileri_sifreli", sa.Text, nullable=False),
        sa.Column("aktif", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("son_senkron", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"pazaryeri IN ({PAZARYERI_SQL})", name="ck_pazaryeri_baglantilari_pazaryeri"),
    )
    op.create_index("ix_pazaryeri_baglantilari_tenant_id", BAGLANTI, ["tenant_id"])

    op.create_table(
        SIPARIS,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        _created_at(),
        sa.Column("baglanti_id", UUID, sa.ForeignKey(f"{BAGLANTI}.id", ondelete="SET NULL"), nullable=True),
        sa.Column("pazaryeri", sa.String(16), nullable=False),
        sa.Column("siparis_no", sa.String(64), nullable=False),
        sa.Column("siparis_tarihi", sa.Date, nullable=False),
        sa.Column("pazaryeri_durumu", sa.String(64), nullable=True),
        sa.Column("durum", sa.String(16), nullable=False, server_default="yeni"),
        sa.Column("hata_mesaji", sa.Text, nullable=True),
        sa.Column("musteri_ad", sa.String(255), nullable=False),
        sa.Column("musteri_tckn_vkn", sa.String(11), nullable=True),
        sa.Column("musteri_adres", sa.Text, nullable=True),
        sa.Column("toplam_kdv_dahil", sa.Numeric(19, 2), nullable=False, server_default="0"),
        sa.Column("komisyon_tutari", sa.Numeric(19, 2), nullable=False, server_default="0"),
        sa.Column("kargo_tutari", sa.Numeric(19, 2), nullable=False, server_default="0"),
        sa.Column("satirlar", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("ham", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fatura_id", UUID, sa.ForeignKey("faturalar.id", ondelete="SET NULL"), nullable=True),
        sa.Column("iptal_uyari", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("guncelleme_zamani", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "pazaryeri", "siparis_no", name="uq_pazaryeri_siparisleri_siparis"),
        sa.CheckConstraint("durum IN ('yeni','faturalandi','iptal','hata')", name="ck_pazaryeri_siparisleri_durum"),
        sa.CheckConstraint(f"pazaryeri IN ({PAZARYERI_SQL})", name="ck_pazaryeri_siparisleri_pazaryeri"),
    )
    op.create_index("ix_pazaryeri_siparisleri_tenant_id", SIPARIS, ["tenant_id"])
    op.create_index("ix_pazaryeri_siparisleri_baglanti_id", SIPARIS, ["baglanti_id"])
    op.create_index("ix_pazaryeri_siparisleri_cari_id", SIPARIS, ["cari_id"])
    op.create_index("ix_pazaryeri_siparisleri_fatura_id", SIPARIS, ["fatura_id"])

    op.create_table(
        ESLEME,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        _created_at(),
        sa.Column("pazaryeri", sa.String(16), nullable=False),
        sa.Column("barkod", sa.String(64), nullable=True),
        sa.Column("stok_kodu", sa.String(64), nullable=True),
        sa.Column("urun_id", UUID, sa.ForeignKey("urunler.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("tenant_id", "pazaryeri", "barkod", name="uq_pazaryeri_urun_eslemeleri_barkod"),
        sa.UniqueConstraint("tenant_id", "pazaryeri", "stok_kodu", name="uq_pazaryeri_urun_eslemeleri_stok_kodu"),
        sa.CheckConstraint("barkod IS NOT NULL OR stok_kodu IS NOT NULL", name="ck_pazaryeri_urun_eslemeleri_anahtar"),
        sa.CheckConstraint(f"pazaryeri IN ({PAZARYERI_SQL})", name="ck_pazaryeri_urun_eslemeleri_pazaryeri"),
    )
    op.create_index("ix_pazaryeri_urun_eslemeleri_tenant_id", ESLEME, ["tenant_id"])
    op.create_index("ix_pazaryeri_urun_eslemeleri_urun_id", ESLEME, ["urun_id"])

    for tablo in TABLOLAR:
        for stmt in enable_rls_sql(tablo):
            op.execute(stmt)
        op.execute(f"REVOKE ALL ON {tablo} FROM app_rw")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tablo} TO app_rw")


def downgrade() -> None:
    for tablo in reversed(TABLOLAR):
        for stmt in disable_rls_sql(tablo):
            op.execute(stmt)
    op.drop_table(ESLEME)
    op.drop_table(SIPARIS)
    op.drop_table(BAGLANTI)
