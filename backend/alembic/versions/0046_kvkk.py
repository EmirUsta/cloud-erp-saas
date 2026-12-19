"""kvkk: anonimlestirme islem kaydi (append-only) ve firma aydinlatma metni, RLS

Revision ID: 0046_kvkk
Revises: 0044_pazaryeri
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0046_kvkk"
down_revision = "0044_pazaryeri"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
ISLEM = "kvkk_islemleri"
AYDINLATMA = "kvkk_aydinlatma_metinleri"


def _tenant_kolonu() -> sa.Column:
    return sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        ISLEM,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("kullanici_id", UUID, nullable=False),
        sa.Column("islem", sa.String(32), nullable=False),
        sa.Column("cari_id", UUID, nullable=False),
        sa.Column("etiket", sa.String(64), nullable=False),
        sa.Column("degisen_alanlar", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("korunan_alanlar", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("siparis_idleri", postgresql.JSONB, nullable=False, server_default="[]"),
    )
    op.create_index("ix_kvkk_islemleri_tenant_id", ISLEM, ["tenant_id"])
    op.create_index("ix_kvkk_islemleri_cari_id", ISLEM, ["cari_id"])

    op.create_table(
        AYDINLATMA,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("metin", sa.Text, nullable=False),
        sa.Column("guncelleyen_id", UUID, nullable=True),
        sa.Column("guncelleme_zamani", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", name="uq_kvkk_aydinlatma_metinleri_tenant"),
    )
    op.create_index("ix_kvkk_aydinlatma_metinleri_tenant_id", AYDINLATMA, ["tenant_id"])

    for stmt in enable_rls_sql(ISLEM):
        op.execute(stmt)
    for stmt in enable_rls_sql(AYDINLATMA):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {ISLEM} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {ISLEM} TO app_rw")
    op.execute(f"REVOKE ALL ON {AYDINLATMA} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON {AYDINLATMA} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(AYDINLATMA):
        op.execute(stmt)
    for stmt in disable_rls_sql(ISLEM):
        op.execute(stmt)
    op.drop_index("ix_kvkk_aydinlatma_metinleri_tenant_id", table_name=AYDINLATMA)
    op.drop_table(AYDINLATMA)
    op.drop_index("ix_kvkk_islemleri_cari_id", table_name=ISLEM)
    op.drop_index("ix_kvkk_islemleri_tenant_id", table_name=ISLEM)
    op.drop_table(ISLEM)
