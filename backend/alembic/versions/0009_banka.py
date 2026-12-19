"""banka ekstre icerik ve satirlar

Revision ID: 0009_banka
Revises: 0007_gib_uyum
Create Date: 2026-10-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0009_banka"
down_revision = "0007_gib_uyum"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def _base() -> list[sa.Column]:
    return [
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "banka_ekstre_icerikler",
        *_base(),
        sa.Column("hesap_id", UUID, sa.ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("dosya_adi", sa.String(255), nullable=False),
        sa.Column("dosya_hash", sa.String(64), nullable=False),
        sa.Column("satir_sayisi", sa.Integer, nullable=False, server_default="0"),
        sa.UniqueConstraint("tenant_id", "hesap_id", "dosya_hash", name="uq_banka_icerik_hash"),
    )
    op.create_index("ix_banka_ekstre_icerikler_tenant_id", "banka_ekstre_icerikler", ["tenant_id"])
    op.create_index("ix_banka_ekstre_icerikler_hesap_id", "banka_ekstre_icerikler", ["hesap_id"])

    op.create_table(
        "banka_ekstre_satirlar",
        *_base(),
        sa.Column(
            "icerik_id", UUID, sa.ForeignKey("banka_ekstre_icerikler.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("hesap_id", UUID, sa.ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("aciklama", sa.Text, nullable=False, server_default=""),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("bakiye", sa.Numeric(19, 4)),
        sa.Column("referans", sa.String(128)),
        sa.Column("durum", sa.String(16), nullable=False, server_default="bekliyor"),
        sa.Column("onerilen_cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="SET NULL")),
        sa.Column("onerilen_fatura_id", UUID, sa.ForeignKey("faturalar.id", ondelete="SET NULL")),
        sa.Column("guven", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("kasa_hareket_id", UUID, sa.ForeignKey("kasa_hareketler.id", ondelete="RESTRICT")),
        sa.Column("dedupe_key", sa.String(64), nullable=False),
        sa.UniqueConstraint("tenant_id", "dedupe_key", name="uq_banka_satir_dedupe"),
        sa.CheckConstraint("durum IN ('bekliyor','eslesti','yok_sayildi')", name="ck_banka_satir_durum"),
    )
    op.create_index("ix_banka_ekstre_satirlar_tenant_id", "banka_ekstre_satirlar", ["tenant_id"])
    op.create_index("ix_banka_ekstre_satirlar_icerik_id", "banka_ekstre_satirlar", ["icerik_id"])
    op.create_index("ix_banka_ekstre_satirlar_hesap_id", "banka_ekstre_satirlar", ["hesap_id"])

    for table in ("banka_ekstre_icerikler", "banka_ekstre_satirlar"):
        for stmt in enable_rls_sql(table):
            op.execute(stmt)
    op.execute("GRANT SELECT, INSERT ON banka_ekstre_icerikler TO app_rw")
    op.execute("GRANT SELECT, INSERT, UPDATE ON banka_ekstre_satirlar TO app_rw")


def downgrade() -> None:
    for table in ("banka_ekstre_satirlar", "banka_ekstre_icerikler"):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
