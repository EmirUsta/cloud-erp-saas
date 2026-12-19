"""cari_hareket and kasa

Revision ID: 0003_kasa
Revises: 0001
Create Date: 2026-10-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0003_kasa"
down_revision = "0001"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def _tenant_cols() -> list[sa.Column]:
    return [
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "cari_hareketler",
        *_tenant_cols(),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tip", sa.String(8), nullable=False),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("tarih", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("kaynak_tip", sa.String(32)),
        sa.Column("kaynak_id", UUID),
        sa.Column("aciklama", sa.Text),
        sa.CheckConstraint("tip IN ('borc','alacak')", name="ck_cari_hareketler_tip"),
        sa.CheckConstraint("tutar > 0", name="ck_cari_hareketler_tutar"),
    )
    op.create_index("ix_cari_hareketler_tenant_id", "cari_hareketler", ["tenant_id"])
    op.create_index("ix_cari_hareketler_cari_id", "cari_hareketler", ["cari_id"])

    op.create_table(
        "kasa_hesaplar",
        *_tenant_cols(),
        sa.Column("ad", sa.String(255), nullable=False),
        sa.Column("tip", sa.String(8), nullable=False),
        sa.Column("para_birimi", sa.String(3), nullable=False, server_default="TRY"),
        sa.Column("iban", sa.String(34)),
        sa.CheckConstraint("tip IN ('kasa','banka')", name="ck_kasa_hesaplar_tip"),
    )
    op.create_index("ix_kasa_hesaplar_tenant_id", "kasa_hesaplar", ["tenant_id"])

    op.create_table(
        "kasa_hareketler",
        *_tenant_cols(),
        sa.Column("hesap_id", UUID, sa.ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tip", sa.String(8), nullable=False),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("tarih", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="RESTRICT")),
        sa.Column("aciklama", sa.Text),
        sa.CheckConstraint("tip IN ('giris','cikis')", name="ck_kasa_hareketler_tip"),
        sa.CheckConstraint("tutar > 0", name="ck_kasa_hareketler_tutar"),
    )
    op.create_index("ix_kasa_hareketler_tenant_id", "kasa_hareketler", ["tenant_id"])
    op.create_index("ix_kasa_hareketler_hesap_id", "kasa_hareketler", ["hesap_id"])
    op.create_index("ix_kasa_hareketler_cari_id", "kasa_hareketler", ["cari_id"])

    for table in ("cari_hareketler", "kasa_hesaplar", "kasa_hareketler"):
        for stmt in enable_rls_sql(table):
            op.execute(stmt)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_rw")


def downgrade() -> None:
    for table in ("kasa_hareketler", "kasa_hesaplar", "cari_hareketler"):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
