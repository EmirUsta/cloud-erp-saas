"""doviz: doviz_kurlari (global TCMB kurlari), firma_kurlari (RLS, firma manuel kuru)

Revision ID: 0018_doviz
Revises: 0017_depo
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0018_doviz"
down_revision = "0017_depo"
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
        "doviz_kurlari",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("para_birimi", sa.String(3), nullable=False),
        sa.Column("birim", sa.Integer, nullable=False, server_default="1"),
        sa.Column("doviz_alis", sa.Numeric(19, 6)),
        sa.Column("doviz_satis", sa.Numeric(19, 6)),
        sa.Column("efektif_alis", sa.Numeric(19, 6)),
        sa.Column("efektif_satis", sa.Numeric(19, 6)),
        sa.Column("kaynak", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tarih", "para_birimi", "kaynak", name="uq_doviz_kurlari_tarih_pb_kaynak"),
        sa.CheckConstraint("birim > 0", name="ck_doviz_kurlari_birim"),
        sa.CheckConstraint("kaynak IN ('tcmb','manuel')", name="ck_doviz_kurlari_kaynak"),
    )
    op.execute("REVOKE ALL ON doviz_kurlari FROM app_rw")
    op.execute("GRANT SELECT, INSERT, UPDATE ON doviz_kurlari TO app_rw")

    op.create_table(
        "firma_kurlari",
        *_tenant_cols(),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("para_birimi", sa.String(3), nullable=False),
        sa.Column("kur", sa.Numeric(19, 6), nullable=False),
        sa.Column("aciklama", sa.String(255)),
        sa.UniqueConstraint("tenant_id", "tarih", "para_birimi", name="uq_firma_kurlari_tenant_tarih_pb"),
        sa.CheckConstraint("kur > 0", name="ck_firma_kurlari_kur"),
    )
    op.create_index("ix_firma_kurlari_tenant_id", "firma_kurlari", ["tenant_id"])
    op.create_index("ix_firma_kurlari_tarih", "firma_kurlari", ["tarih"])
    for stmt in enable_rls_sql("firma_kurlari"):
        op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON firma_kurlari TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql("firma_kurlari"):
        op.execute(stmt)
    op.drop_index("ix_firma_kurlari_tarih", table_name="firma_kurlari")
    op.drop_index("ix_firma_kurlari_tenant_id", table_name="firma_kurlari")
    op.drop_table("firma_kurlari")
    op.drop_table("doviz_kurlari")
