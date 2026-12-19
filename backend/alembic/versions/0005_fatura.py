"""fatura: faturalar, fatura_satirlari, fatura_sayaclari, RLS

Revision ID: 0005_fatura
Revises: 0004_merge
Create Date: 2026-10-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0005_fatura"
down_revision = "0004_merge"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def _tenant_cols() -> list[sa.Column]:
    return [
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def _num() -> sa.Numeric:
    return sa.Numeric(19, 4)


def upgrade() -> None:
    op.create_table(
        "faturalar",
        *_tenant_cols(),
        sa.Column("tip", sa.String(8), nullable=False),
        sa.Column("durum", sa.String(8), nullable=False),
        sa.Column("no", sa.String(32)),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("vade_tarihi", sa.Date),
        sa.Column("para_birimi", sa.String(3), nullable=False, server_default="TRY"),
        sa.Column("matrah", _num(), nullable=False),
        sa.Column("kdv_toplam", _num(), nullable=False),
        sa.Column("tevkifat_toplam", _num(), nullable=False),
        sa.Column("genel_toplam", _num(), nullable=False),
        sa.Column("aciklama", sa.Text),
        sa.UniqueConstraint("tenant_id", "no", name="uq_faturalar_tenant_no"),
        sa.CheckConstraint("tip IN ('satis','alis')", name="ck_faturalar_tip"),
        sa.CheckConstraint("durum IN ('taslak','onayli','iptal')", name="ck_faturalar_durum"),
    )
    op.create_index("ix_faturalar_tenant_id", "faturalar", ["tenant_id"])
    op.create_index("ix_faturalar_cari_id", "faturalar", ["cari_id"])

    op.create_table(
        "fatura_satirlari",
        *_tenant_cols(),
        sa.Column("fatura_id", UUID, sa.ForeignKey("faturalar.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sira", sa.Integer, nullable=False),
        sa.Column("urun_id", UUID),
        sa.Column("aciklama", sa.Text),
        sa.Column("miktar", _num(), nullable=False),
        sa.Column("birim", sa.String(16), nullable=False),
        sa.Column("birim_fiyat", _num(), nullable=False),
        sa.Column("iskonto_yuzde", _num()),
        sa.Column("iskonto_tutar", _num()),
        sa.Column("kdv_orani", sa.Integer, nullable=False),
        sa.Column("tevkifat_pay", sa.Integer),
        sa.Column("tevkifat_payda", sa.Integer),
        sa.Column("brut_tutar", _num(), nullable=False),
        sa.Column("iskonto_hesap", _num(), nullable=False),
        sa.Column("matrah", _num(), nullable=False),
        sa.Column("kdv_tutar", _num(), nullable=False),
        sa.Column("tevkifat_tutar", _num(), nullable=False),
        sa.Column("toplam", _num(), nullable=False),
    )
    op.create_index("ix_fatura_satirlari_tenant_id", "fatura_satirlari", ["tenant_id"])
    op.create_index("ix_fatura_satirlari_fatura_id", "fatura_satirlari", ["fatura_id"])

    op.create_table(
        "fatura_sayaclari",
        *_tenant_cols(),
        sa.Column("tip", sa.String(8), nullable=False),
        sa.Column("yil", sa.Integer, nullable=False),
        sa.Column("son_no", sa.Integer, nullable=False),
        sa.UniqueConstraint("tenant_id", "tip", "yil", name="uq_fatura_sayaclari"),
    )
    op.create_index("ix_fatura_sayaclari_tenant_id", "fatura_sayaclari", ["tenant_id"])

    for table in ("faturalar", "fatura_satirlari", "fatura_sayaclari"):
        for stmt in enable_rls_sql(table):
            op.execute(stmt)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_rw")


def downgrade() -> None:
    for table in ("fatura_sayaclari", "fatura_satirlari", "faturalar"):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
