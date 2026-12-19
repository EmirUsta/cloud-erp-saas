"""firma basina e-fatura entegratör ayarı, RLS

Revision ID: 0060_efatura_entegrator
Revises: 0051_performans_rls
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0060_efatura_entegrator"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "efatura_entegrator_ayarlari"


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("saglayici", sa.String(16), nullable=False),
        sa.Column("ortam", sa.String(8), nullable=False),
        sa.Column("api_anahtar_sifreli", sa.Text, nullable=True),
        sa.Column("api_anahtar_son4", sa.String(4), nullable=True),
        sa.Column("etiket", sa.String(64), nullable=True),
        sa.Column("aktif", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("guncelleme", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", name="uq_efatura_entegrator_ayarlari_tenant"),
        sa.CheckConstraint("saglayici IN ('mock','nilvera')", name="ck_efatura_entegrator_ayarlari_saglayici"),
        sa.CheckConstraint("ortam IN ('test','canli')", name="ck_efatura_entegrator_ayarlari_ortam"),
    )
    op.create_index("ix_efatura_entegrator_ayarlari_tenant_id", TABLO, ["tenant_id"])
    for stmt in enable_rls_sql(TABLO):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {TABLO} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {TABLO} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(TABLO):
        op.execute(stmt)
    op.drop_table(TABLO)
