"""hatirlatma tercihleri (kullanici bazli ertele/gizle), RLS

Revision ID: 0043_hatirlatma
Revises: 0040_kur_farki
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0043_hatirlatma"
down_revision = "0040_kur_farki"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "hatirlatma_tercihleri"


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("anahtar", sa.String(160), nullable=False),
        sa.Column("gizle", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("ertele_bitis", sa.Date, nullable=True),
        sa.Column(
            "guncelleme_zamani", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("tenant_id", "user_id", "anahtar", name="uq_hatirlatma_tercihleri_kullanici_anahtar"),
        sa.CheckConstraint("char_length(anahtar) BETWEEN 1 AND 160", name="ck_hatirlatma_tercihleri_anahtar"),
    )
    op.create_index("ix_hatirlatma_tercihleri_tenant_id", TABLO, ["tenant_id"])
    op.create_index("ix_hatirlatma_tercihleri_user_id", TABLO, ["user_id"])

    for stmt in enable_rls_sql(TABLO):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {TABLO} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {TABLO} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(TABLO):
        op.execute(stmt)
    op.drop_table(TABLO)
