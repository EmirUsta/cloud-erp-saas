"""muhasebe: hesap plani, yevmiye fisleri (append-only), ayarlar, RLS

Revision ID: 0012_muhasebe
Revises: 0011_guvenlik
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0012_muhasebe"
down_revision = "0011_guvenlik"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)

GRANTS = {
    "muhasebe_hesaplar": "SELECT, INSERT, UPDATE, DELETE",
    "yevmiye_fisleri": "SELECT, INSERT",
    "yevmiye_kalemleri": "SELECT, INSERT",
    "yevmiye_sayaclari": "SELECT, INSERT, UPDATE",
    "muhasebe_ayarlari": "SELECT, INSERT, UPDATE",
    "muhasebe_bekleyenler": "SELECT, INSERT, DELETE",
}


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
        "muhasebe_hesaplar",
        *_tenant_cols(),
        sa.Column("kod", sa.String(10), nullable=False),
        sa.Column("ad", sa.String(255), nullable=False),
        sa.Column("tip", sa.String(8), nullable=False),
        sa.Column("ust_kod", sa.String(10)),
        sa.Column("aktif", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("sistem", sa.Boolean, nullable=False, server_default="false"),
        sa.UniqueConstraint("tenant_id", "kod", name="uq_muhasebe_hesaplar_tenant_kod"),
        sa.CheckConstraint(
            "tip IN ('varlik','borc','ozkaynak','gelir','gider','maliyet','nazim')",
            name="ck_muhasebe_hesaplar_tip",
        ),
        sa.CheckConstraint(
            "kod ~ '^([0-9]{2}|[0-9]{3}|[0-9]{3}\\.[0-9]{2})$'", name="ck_muhasebe_hesaplar_kod"
        ),
    )
    op.create_index("ix_muhasebe_hesaplar_tenant_id", "muhasebe_hesaplar", ["tenant_id"])

    op.create_table(
        "yevmiye_fisleri",
        *_tenant_cols(),
        sa.Column("yil", sa.Integer, nullable=False),
        sa.Column("fis_no", sa.Integer, nullable=False),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("aciklama", sa.Text),
        sa.Column("kaynak_tip", sa.String(8), nullable=False),
        sa.Column("kaynak_id", UUID),
        sa.Column(
            "ters_fis_id", UUID, sa.ForeignKey("yevmiye_fisleri.id", ondelete="RESTRICT")
        ),
        sa.Column("durum", sa.String(8), nullable=False, server_default="kesin"),
        sa.UniqueConstraint("tenant_id", "yil", "fis_no", name="uq_yevmiye_fisleri_no"),
        sa.CheckConstraint(
            "kaynak_tip IN ('fatura','tahsilat','odeme','manuel','acilis','iptal')",
            name="ck_yevmiye_fisleri_kaynak_tip",
        ),
        sa.CheckConstraint("durum IN ('kesin')", name="ck_yevmiye_fisleri_durum"),
    )
    op.create_index("ix_yevmiye_fisleri_tenant_id", "yevmiye_fisleri", ["tenant_id"])
    op.create_index("ix_yevmiye_fisleri_tarih", "yevmiye_fisleri", ["tarih"])
    op.create_index("ix_yevmiye_fisleri_kaynak_id", "yevmiye_fisleri", ["kaynak_id"])
    op.create_index(
        "uq_yevmiye_fisleri_ters",
        "yevmiye_fisleri",
        ["ters_fis_id"],
        unique=True,
        postgresql_where=sa.text("ters_fis_id IS NOT NULL"),
    )

    op.create_table(
        "yevmiye_kalemleri",
        *_tenant_cols(),
        sa.Column("fis_id", UUID, sa.ForeignKey("yevmiye_fisleri.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sira", sa.Integer, nullable=False),
        sa.Column("hesap_id", UUID, sa.ForeignKey("muhasebe_hesaplar.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("borc", _num(), nullable=False),
        sa.Column("alacak", _num(), nullable=False),
        sa.Column("aciklama", sa.Text),
        sa.CheckConstraint(
            "borc >= 0 AND alacak >= 0 AND ((borc > 0 AND alacak = 0) OR (borc = 0 AND alacak > 0))",
            name="ck_yevmiye_kalemleri_tutar",
        ),
    )
    op.create_index("ix_yevmiye_kalemleri_tenant_id", "yevmiye_kalemleri", ["tenant_id"])
    op.create_index("ix_yevmiye_kalemleri_fis_id", "yevmiye_kalemleri", ["fis_id"])
    op.create_index("ix_yevmiye_kalemleri_hesap_id", "yevmiye_kalemleri", ["hesap_id"])

    op.create_table(
        "yevmiye_sayaclari",
        *_tenant_cols(),
        sa.Column("yil", sa.Integer, nullable=False),
        sa.Column("son_no", sa.Integer, nullable=False),
        sa.UniqueConstraint("tenant_id", "yil", name="uq_yevmiye_sayaclari"),
    )
    op.create_index("ix_yevmiye_sayaclari_tenant_id", "yevmiye_sayaclari", ["tenant_id"])

    op.create_table(
        "muhasebe_ayarlari",
        *_tenant_cols(),
        sa.Column("satis_hesabi", sa.String(10), nullable=False),
        sa.Column("alis_hesabi", sa.String(10), nullable=False),
        sa.Column("alici_hesabi", sa.String(10), nullable=False),
        sa.Column("satici_hesabi", sa.String(10), nullable=False),
        sa.Column("hesaplanan_kdv", sa.String(10), nullable=False),
        sa.Column("indirilecek_kdv", sa.String(10), nullable=False),
        sa.Column("kasa_banka_hesap_esleme", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("kilit_tarihi", sa.Date),
        sa.UniqueConstraint("tenant_id", name="uq_muhasebe_ayarlari_tenant"),
    )
    op.create_index("ix_muhasebe_ayarlari_tenant_id", "muhasebe_ayarlari", ["tenant_id"])

    op.create_table(
        "muhasebe_bekleyenler",
        *_tenant_cols(),
        sa.Column("kaynak_tip", sa.String(8), nullable=False),
        sa.Column("kaynak_id", UUID, nullable=False),
        sa.Column("neden", sa.String(255), nullable=False),
        sa.UniqueConstraint("tenant_id", "kaynak_tip", "kaynak_id", name="uq_muhasebe_bekleyen"),
    )
    op.create_index("ix_muhasebe_bekleyenler_tenant_id", "muhasebe_bekleyenler", ["tenant_id"])

    for table, grant in GRANTS.items():
        for stmt in enable_rls_sql(table):
            op.execute(stmt)
        op.execute(f"REVOKE ALL ON {table} FROM app_rw")
        op.execute(f"GRANT {grant} ON {table} TO app_rw")


def downgrade() -> None:
    for table in (
        "muhasebe_bekleyenler",
        "muhasebe_ayarlari",
        "yevmiye_sayaclari",
        "yevmiye_kalemleri",
        "yevmiye_fisleri",
        "muhasebe_hesaplar",
    ):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
