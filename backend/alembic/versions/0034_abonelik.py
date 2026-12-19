"""abonelik: plan/abonelik kaydi ve append-only odeme gecmisi, RLS

Revision ID: 0034_abonelik
Revises: 0028_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0034_abonelik"
down_revision = "0028_merge"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
ABONELIK = "abonelikler"
ODEME = "abonelik_odemeleri"
PLAN_SQL = "'ucretsiz','baslangic','profesyonel','musavir_paketi'"


def _tenant_kolonu() -> sa.Column:
    return sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)


def _zaman(ad: str, nullable: bool = True) -> sa.Column:
    return sa.Column(ad, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        ABONELIK,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("plan", sa.String(16), nullable=False),
        sa.Column("durum", sa.String(16), nullable=False),
        _zaman("deneme_bitis"),
        _zaman("donem_bitis"),
        _zaman("odeme_gecikme_baslangic"),
        sa.Column("bekleyen_plan", sa.String(16)),
        sa.Column("saglayici_ref", sa.String(64)),
        sa.Column("guncelleme_zamani", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", name="uq_abonelikler_tenant"),
        sa.CheckConstraint(f"plan IN ({PLAN_SQL})", name="ck_abonelikler_plan"),
        sa.CheckConstraint(
            f"bekleyen_plan IS NULL OR bekleyen_plan IN ({PLAN_SQL})", name="ck_abonelikler_bekleyen_plan"
        ),
        sa.CheckConstraint(
            "durum IN ('deneme','aktif','odeme_bekliyor','iptal')", name="ck_abonelikler_durum"
        ),
    )
    op.create_index("ix_abonelikler_tenant_id", ABONELIK, ["tenant_id"])

    op.create_table(
        ODEME,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("plan", sa.String(16), nullable=False),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("para_birimi", sa.String(3), nullable=False),
        sa.Column("durum", sa.String(16), nullable=False),
        sa.Column("saglayici_ref", sa.String(64), nullable=False),
        sa.Column("aciklama", sa.String(255)),
        sa.CheckConstraint(f"plan IN ({PLAN_SQL})", name="ck_abonelik_odemeleri_plan"),
        sa.CheckConstraint("durum IN ('basarili','basarisiz')", name="ck_abonelik_odemeleri_durum"),
        sa.CheckConstraint("tutar >= 0", name="ck_abonelik_odemeleri_tutar"),
    )
    op.create_index("ix_abonelik_odemeleri_tenant_id", ODEME, ["tenant_id"])

    for stmt in enable_rls_sql(ABONELIK):
        op.execute(stmt)
    for stmt in enable_rls_sql(ODEME):
        op.execute(stmt)
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON {ABONELIK} TO app_rw")
    op.execute(f"REVOKE ALL ON {ODEME} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {ODEME} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(ODEME):
        op.execute(stmt)
    for stmt in disable_rls_sql(ABONELIK):
        op.execute(stmt)
    op.drop_index("ix_abonelik_odemeleri_tenant_id", table_name=ODEME)
    op.drop_table(ODEME)
    op.drop_index("ix_abonelikler_tenant_id", table_name=ABONELIK)
    op.drop_table(ABONELIK)
