"""fatura e-posta gonderim kayitlari (append-only), RLS

Revision ID: 0045_fatura_gonderim
Revises: 0043_hatirlatma
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0045_fatura_gonderim"
down_revision = "0043_hatirlatma"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "fatura_gonderimleri"


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("fatura_id", UUID, sa.ForeignKey("faturalar.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("kullanici_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("alici", sa.String(255), nullable=False),
        sa.Column("konu", sa.String(255), nullable=False),
        sa.Column("durum", sa.String(16), nullable=False),
        sa.Column("hata", sa.Text, nullable=True),
        sa.Column("ek_adi", sa.String(255), nullable=False),
        sa.Column("ek_boyutu", sa.Integer, nullable=False),
        sa.CheckConstraint("durum IN ('gonderildi','hata')", name="ck_fatura_gonderimleri_durum"),
    )
    op.create_index("ix_fatura_gonderimleri_tenant_id", TABLO, ["tenant_id"])
    op.create_index("ix_fatura_gonderimleri_fatura_id", TABLO, ["fatura_id"])
    op.create_index("ix_fatura_gonderimleri_kullanici_id", TABLO, ["kullanici_id"])

    for stmt in enable_rls_sql(TABLO):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {TABLO} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {TABLO} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(TABLO):
        op.execute(stmt)
    op.drop_table(TABLO)
