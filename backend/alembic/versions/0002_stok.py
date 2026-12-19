"""stok: urunler, stok_hareketleri, RLS

Revision ID: 0002_stok
Revises: 0001
Create Date: 2026-10-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0002_stok"
down_revision = "0001"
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
        "urunler",
        *_tenant_cols(),
        sa.Column("kod", sa.String(64), nullable=False),
        sa.Column("ad", sa.String(255), nullable=False),
        sa.Column("birim", sa.String(16), nullable=False),
        sa.Column("kdv_orani", sa.Integer, nullable=False),
        sa.Column("alis_fiyati", sa.Numeric(19, 4), nullable=False),
        sa.Column("satis_fiyati", sa.Numeric(19, 4), nullable=False),
        sa.Column("aktif", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("tenant_id", "kod", name="uq_urunler_tenant_kod"),
        sa.CheckConstraint("kdv_orani IN (0,1,10,20)", name="ck_urunler_kdv_orani"),
    )
    op.create_index("ix_urunler_tenant_id", "urunler", ["tenant_id"])

    op.create_table(
        "stok_hareketleri",
        *_tenant_cols(),
        sa.Column("urun_id", UUID, sa.ForeignKey("urunler.id", ondelete="CASCADE"), nullable=False),
        sa.Column("miktar", sa.Numeric(19, 4), nullable=False),
        sa.Column("tip", sa.String(16), nullable=False),
        sa.Column("kaynak_tip", sa.String(32)),
        sa.Column("kaynak_id", UUID),
        sa.Column("aciklama", sa.Text),
        sa.CheckConstraint("tip IN ('giris','cikis','duzeltme')", name="ck_stok_hareketleri_tip"),
    )
    op.create_index("ix_stok_hareketleri_tenant_id", "stok_hareketleri", ["tenant_id"])
    op.create_index("ix_stok_hareketleri_urun_id", "stok_hareketleri", ["urun_id"])

    for table in ("urunler", "stok_hareketleri"):
        for stmt in enable_rls_sql(table):
            op.execute(stmt)

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON urunler TO app_rw")
    op.execute("REVOKE ALL ON stok_hareketleri FROM app_rw")
    op.execute("GRANT SELECT, INSERT ON stok_hareketleri TO app_rw")


def downgrade() -> None:
    for table in ("stok_hareketleri", "urunler"):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
    op.drop_table("stok_hareketleri")
    op.drop_table("urunler")
