"""denetim: append-only kullanici/istek denetim kaydi, RLS

Revision ID: 0029_denetim
Revises: 0028_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0029_denetim"
down_revision = "0028_merge"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "denetim_kayitlari"


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("zaman", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("kullanici_id", UUID),
        sa.Column("musavir_id", UUID),
        sa.Column("kimlik_turu", sa.String(16), nullable=False),
        sa.Column("olay", sa.String(32), nullable=False),
        sa.Column("ip", sa.String(45), nullable=False),
        sa.Column("user_agent", sa.String(255), nullable=False, server_default=""),
        sa.Column("yontem", sa.String(8), nullable=False),
        sa.Column("yol", sa.String(512), nullable=False),
        sa.Column("durum_kodu", sa.Integer, nullable=False),
        sa.Column("sure_ms", sa.Integer, nullable=False),
        sa.Column("istek_id", UUID, nullable=False),
        sa.CheckConstraint(
            "kimlik_turu IN ('kullanici','musavir','anonim')", name="ck_denetim_kayitlari_kimlik_turu"
        ),
    )
    op.create_index("ix_denetim_kayitlari_tenant_id", TABLO, ["tenant_id"])
    op.create_index("ix_denetim_kayitlari_tenant_zaman", TABLO, ["tenant_id", "zaman"])

    for stmt in enable_rls_sql(TABLO):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {TABLO} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {TABLO} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(TABLO):
        op.execute(stmt)
    op.drop_index("ix_denetim_kayitlari_tenant_zaman", table_name=TABLO)
    op.drop_index("ix_denetim_kayitlari_tenant_id", table_name=TABLO)
    op.drop_table(TABLO)
