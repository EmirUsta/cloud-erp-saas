"""irsaliye: irsaliyeler, irsaliye_satirlari, irsaliye_sayaclari, fatura_satirlari.irsaliye_satir_id, RLS

Revision ID: 0021_irsaliye
Revises: 0020_kullanici_roller
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0021_irsaliye"
down_revision = "0020_kullanici_roller"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def _tenant_cols() -> list[sa.Column]:
    return [
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "irsaliyeler",
        *_tenant_cols(),
        sa.Column("tip", sa.String(8), nullable=False),
        sa.Column("durum", sa.String(12), nullable=False),
        sa.Column("no", sa.String(32)),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("depo_id", UUID, sa.ForeignKey("depolar.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("sevk_tarihi", sa.Date),
        sa.Column("teslim_alan", sa.String(255)),
        sa.Column("arac_plaka", sa.String(16)),
        sa.Column("sofor_adi", sa.String(255)),
        sa.Column("aciklama", sa.Text),
        sa.Column("fatura_id", UUID, sa.ForeignKey("faturalar.id", ondelete="SET NULL")),
        sa.CheckConstraint("tip IN ('satis','alis')", name="ck_irsaliyeler_tip"),
        sa.CheckConstraint("durum IN ('taslak','onayli','iptal','faturalandi')", name="ck_irsaliyeler_durum"),
        sa.UniqueConstraint("tenant_id", "tip", "cari_id", "no", name="uq_irsaliyeler_tenant_tip_cari_no"),
    )
    op.create_index("ix_irsaliyeler_tenant_id", "irsaliyeler", ["tenant_id"])
    op.create_index("ix_irsaliyeler_cari_id", "irsaliyeler", ["cari_id"])
    op.create_index("ix_irsaliyeler_depo_id", "irsaliyeler", ["depo_id"])
    op.create_index("ix_irsaliyeler_fatura_id", "irsaliyeler", ["fatura_id"])

    op.create_table(
        "irsaliye_satirlari",
        *_tenant_cols(),
        sa.Column("irsaliye_id", UUID, sa.ForeignKey("irsaliyeler.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sira", sa.Integer, nullable=False),
        sa.Column("urun_id", UUID, sa.ForeignKey("urunler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("miktar", sa.Numeric(19, 4), nullable=False),
        sa.Column("birim", sa.String(16), nullable=False),
        sa.Column("birim_fiyat", sa.Numeric(19, 4)),
        sa.Column("aciklama", sa.Text),
    )
    op.create_index("ix_irsaliye_satirlari_tenant_id", "irsaliye_satirlari", ["tenant_id"])
    op.create_index("ix_irsaliye_satirlari_irsaliye_id", "irsaliye_satirlari", ["irsaliye_id"])
    op.create_index("ix_irsaliye_satirlari_urun_id", "irsaliye_satirlari", ["urun_id"])

    op.create_table(
        "irsaliye_sayaclari",
        *_tenant_cols(),
        sa.Column("yil", sa.Integer, nullable=False),
        sa.Column("son_no", sa.Integer, nullable=False),
        sa.UniqueConstraint("tenant_id", "yil", name="uq_irsaliye_sayaclari"),
    )
    op.create_index("ix_irsaliye_sayaclari_tenant_id", "irsaliye_sayaclari", ["tenant_id"])

    op.add_column("fatura_satirlari", sa.Column("irsaliye_satir_id", UUID, nullable=True))
    op.create_foreign_key(
        "fk_fatura_satirlari_irsaliye_satir_id",
        "fatura_satirlari",
        "irsaliye_satirlari",
        ["irsaliye_satir_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_fatura_satirlari_irsaliye_satir_id", "fatura_satirlari", ["irsaliye_satir_id"])

    for table in ("irsaliyeler", "irsaliye_satirlari", "irsaliye_sayaclari"):
        for stmt in enable_rls_sql(table):
            op.execute(stmt)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_rw")


def downgrade() -> None:
    op.drop_index("ix_fatura_satirlari_irsaliye_satir_id", table_name="fatura_satirlari")
    op.drop_constraint("fk_fatura_satirlari_irsaliye_satir_id", "fatura_satirlari", type_="foreignkey")
    op.drop_column("fatura_satirlari", "irsaliye_satir_id")

    for table in ("irsaliye_sayaclari", "irsaliye_satirlari", "irsaliyeler"):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
