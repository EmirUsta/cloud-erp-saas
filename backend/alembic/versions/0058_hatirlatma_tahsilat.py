"""tahsilat hatirlatmalari (vadesi gecmis alacak hatirlatma kayitlari), RLS

Revision ID: 0058_hatirlatma_tahsilat
Revises: 0051_performans_rls
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0058_hatirlatma_tahsilat"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "tahsilat_hatirlatmalari"


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("kanal", sa.String(16), nullable=False),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column(
            "gonderim_zamani", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "olusturan_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.CheckConstraint("kanal IN ('eposta','whatsapp')", name="ck_tahsilat_hatirlatmalari_kanal"),
        sa.CheckConstraint("tutar > 0", name="ck_tahsilat_hatirlatmalari_tutar"),
    )
    op.create_index("ix_tahsilat_hatirlatmalari_tenant_id", TABLO, ["tenant_id"])
    op.create_index("ix_tahsilat_hatirlatmalari_cari_id", TABLO, ["cari_id"])
    op.create_index(
        "ix_tahsilat_hatirlatmalari_tenant_cari_kanal_zaman",
        TABLO,
        ["tenant_id", "cari_id", "kanal", "gonderim_zamani"],
    )

    for stmt in enable_rls_sql(TABLO):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {TABLO} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {TABLO} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(TABLO):
        op.execute(stmt)
    op.drop_index("ix_tahsilat_hatirlatmalari_tenant_cari_kanal_zaman", table_name=TABLO)
    op.drop_index("ix_tahsilat_hatirlatmalari_cari_id", table_name=TABLO)
    op.drop_index("ix_tahsilat_hatirlatmalari_tenant_id", table_name=TABLO)
    op.drop_table(TABLO)
