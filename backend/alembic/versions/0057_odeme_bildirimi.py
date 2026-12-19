"""abonelik: havale/EFT odeme bildirimleri, RLS

Revision ID: 0057_odeme_bildirimi
Revises: 0051_performans_rls
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0057_odeme_bildirimi"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "odeme_bildirimleri"


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("olusturma", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("plan_kodu", sa.String(16), nullable=False),
        sa.Column("donem", sa.String(8), nullable=False),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("odeme_tarihi", sa.Date, nullable=False),
        sa.Column("gonderen_ad", sa.String(120), nullable=False),
        sa.Column("dekont_no", sa.String(64)),
        sa.Column("aciklama", sa.String(255)),
        sa.Column("durum", sa.String(16), nullable=False),
        sa.Column("karar_notu", sa.String(255)),
        sa.Column("karar_zamani", sa.DateTime(timezone=True)),
        sa.CheckConstraint("plan_kodu IN ('baslangic','profesyonel')", name="ck_odeme_bildirimleri_plan"),
        sa.CheckConstraint("donem IN ('aylik','yillik')", name="ck_odeme_bildirimleri_donem"),
        sa.CheckConstraint(
            "durum IN ('bekliyor','onaylandi','reddedildi')", name="ck_odeme_bildirimleri_durum"
        ),
        sa.CheckConstraint("tutar > 0", name="ck_odeme_bildirimleri_tutar"),
        sa.CheckConstraint(
            "durum <> 'reddedildi' OR karar_notu IS NOT NULL", name="ck_odeme_bildirimleri_red_notu"
        ),
    )
    op.create_index("ix_odeme_bildirimleri_tenant_id", TABLO, ["tenant_id"])
    op.create_index(
        "uq_odeme_bildirimleri_bekleyen",
        TABLO,
        ["tenant_id", "plan_kodu"],
        unique=True,
        postgresql_where=sa.text("durum = 'bekliyor'"),
    )
    for stmt in enable_rls_sql(TABLO):
        op.execute(stmt)
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON {TABLO} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(TABLO):
        op.execute(stmt)
    op.drop_index("uq_odeme_bildirimleri_bekleyen", table_name=TABLO)
    op.drop_index("ix_odeme_bildirimleri_tenant_id", table_name=TABLO)
    op.drop_table(TABLO)
