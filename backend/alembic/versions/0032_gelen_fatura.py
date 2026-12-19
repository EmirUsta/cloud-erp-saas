"""gelen_fatura: gelen e-fatura kayitlari ve urun esleme hafizasi, RLS

Revision ID: 0032_gelen_fatura
Revises: 0028_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0032_gelen_fatura"
down_revision = "0028_merge"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
FATURA = "gelen_faturalar"
ESLEME = "gelen_urun_eslemeleri"


def _tenant_kolonu() -> sa.Column:
    return sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        FATURA,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("ettn", sa.String(36), nullable=False),
        sa.Column("dosya_adi", sa.String(255), nullable=False),
        sa.Column("fatura_no", sa.String(64), nullable=False),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("profil", sa.String(32), nullable=False, server_default=""),
        sa.Column("tip", sa.String(32), nullable=False, server_default=""),
        sa.Column("para_birimi", sa.String(3), nullable=False),
        sa.Column("satici_vkn", sa.String(11), nullable=False),
        sa.Column("satici_unvan", sa.String(255), nullable=False),
        sa.Column("odenecek_tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("durum", sa.String(16), nullable=False, server_default="onizleme"),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="SET NULL")),
        sa.Column("fatura_id", UUID, sa.ForeignKey("faturalar.id", ondelete="SET NULL")),
        sa.Column("xml_ham", sa.LargeBinary, nullable=False),
        sa.UniqueConstraint("tenant_id", "ettn", name="uq_gelen_faturalar_tenant_ettn"),
        sa.CheckConstraint("durum IN ('onizleme','aktarildi','reddedildi')", name="ck_gelen_faturalar_durum"),
        sa.CheckConstraint("odenecek_tutar >= 0", name="ck_gelen_faturalar_odenecek_tutar"),
    )
    op.create_index("ix_gelen_faturalar_tenant_id", FATURA, ["tenant_id"])
    op.create_index("ix_gelen_faturalar_cari_id", FATURA, ["cari_id"])
    op.create_index("ix_gelen_faturalar_fatura_id", FATURA, ["fatura_id"])

    op.create_table(
        ESLEME,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tedarikci_id", UUID, sa.ForeignKey("cariler.id", ondelete="CASCADE"), nullable=False),
        sa.Column("satici_kodu", sa.String(64), nullable=False),
        sa.Column("urun_id", UUID, sa.ForeignKey("urunler.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("tenant_id", "tedarikci_id", "satici_kodu", name="uq_gelen_urun_eslemeleri_tedarikci_kod"),
    )
    op.create_index("ix_gelen_urun_eslemeleri_tenant_id", ESLEME, ["tenant_id"])
    op.create_index("ix_gelen_urun_eslemeleri_tedarikci_id", ESLEME, ["tedarikci_id"])
    op.create_index("ix_gelen_urun_eslemeleri_urun_id", ESLEME, ["urun_id"])

    for tablo in (FATURA, ESLEME):
        for stmt in enable_rls_sql(tablo):
            op.execute(stmt)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tablo} TO app_rw")


def downgrade() -> None:
    for tablo in (ESLEME, FATURA):
        for stmt in disable_rls_sql(tablo):
            op.execute(stmt)
    op.drop_table(ESLEME)
    op.drop_table(FATURA)
