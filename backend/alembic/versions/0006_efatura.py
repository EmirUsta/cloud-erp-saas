"""efatura: firma_profili, efatura_gonderimleri, RLS

Revision ID: 0006_efatura
Revises: 0005_fatura
Create Date: 2026-10-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0006_efatura"
down_revision = "0005_fatura"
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
        "firma_profili",
        *_tenant_cols(),
        sa.Column("unvan", sa.String(255), nullable=False),
        sa.Column("vkn", sa.String(11), nullable=False),
        sa.Column("vergi_dairesi", sa.String(128)),
        sa.Column("adres", sa.Text),
        sa.Column("il", sa.String(64)),
        sa.Column("ilce", sa.String(64)),
        sa.Column("ulke", sa.String(64), nullable=False, server_default="Türkiye"),
        sa.Column("email", sa.String(255)),
        sa.Column("telefon", sa.String(32)),
        sa.UniqueConstraint("tenant_id", name="uq_firma_profili_tenant"),
    )
    op.create_index("ix_firma_profili_tenant_id", "firma_profili", ["tenant_id"])

    op.create_table(
        "efatura_gonderimleri",
        *_tenant_cols(),
        sa.Column("fatura_id", UUID, sa.ForeignKey("faturalar.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ettn", UUID, nullable=False),
        sa.Column("xml", sa.Text, nullable=False),
        sa.Column("durum", sa.String(16), nullable=False),
        sa.Column("saglayici", sa.String(32), nullable=False),
        sa.Column("saglayici_ref", sa.String(128)),
        sa.Column("mesaj", sa.Text),
        sa.Column("saklama_bitis", sa.Date, nullable=False),
    )
    op.create_index("ix_efatura_gonderimleri_tenant_id", "efatura_gonderimleri", ["tenant_id"])
    op.create_index("ix_efatura_gonderimleri_fatura_id", "efatura_gonderimleri", ["fatura_id"])

    for table in ("firma_profili", "efatura_gonderimleri"):
        for stmt in enable_rls_sql(table):
            op.execute(stmt)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_rw")


def downgrade() -> None:
    for table in ("efatura_gonderimleri", "firma_profili"):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
