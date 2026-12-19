"""depo: depolar tablosu, stok_hareketleri ve fatura_satirlari depo_id, MERKEZ backfill

Revision ID: 0017_depo
Revises: 0016_cek_kaynak
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0017_depo"
down_revision = "0016_cek_kaynak"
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
        "depolar",
        *_tenant_cols(),
        sa.Column("kod", sa.String(32), nullable=False),
        sa.Column("ad", sa.String(255), nullable=False),
        sa.Column("adres", sa.Text),
        sa.Column("varsayilan", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("aktif", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("tenant_id", "kod", name="uq_depolar_tenant_kod"),
    )
    op.create_index("ix_depolar_tenant_id", "depolar", ["tenant_id"])
    op.create_index(
        "uq_depolar_tenant_varsayilan",
        "depolar",
        ["tenant_id"],
        unique=True,
        postgresql_where=sa.text("varsayilan"),
    )
    op.execute(
        """
        INSERT INTO depolar (id, tenant_id, kod, ad, varsayilan, aktif)
        SELECT gen_random_uuid(), t.id, 'MERKEZ', 'Merkez Depo', true, true
        FROM tenants t
        WHERE EXISTS (SELECT 1 FROM urunler u WHERE u.tenant_id = t.id)
           OR EXISTS (SELECT 1 FROM stok_hareketleri h WHERE h.tenant_id = t.id)
        """
    )

    op.add_column("stok_hareketleri", sa.Column("depo_id", UUID, nullable=True))
    op.execute(
        """
        UPDATE stok_hareketleri h SET depo_id = d.id
        FROM depolar d
        WHERE d.tenant_id = h.tenant_id AND d.varsayilan
        """
    )
    op.alter_column("stok_hareketleri", "depo_id", nullable=False)
    op.create_foreign_key(
        "fk_stok_hareketleri_depo_id", "stok_hareketleri", "depolar", ["depo_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("ix_stok_hareketleri_depo_id", "stok_hareketleri", ["depo_id"])

    op.add_column("fatura_satirlari", sa.Column("depo_id", UUID, nullable=True))
    op.execute(
        """
        UPDATE fatura_satirlari s SET depo_id = d.id
        FROM depolar d
        WHERE d.tenant_id = s.tenant_id AND d.varsayilan
        """
    )
    op.create_foreign_key(
        "fk_fatura_satirlari_depo_id", "fatura_satirlari", "depolar", ["depo_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("ix_fatura_satirlari_depo_id", "fatura_satirlari", ["depo_id"])

    for stmt in enable_rls_sql("depolar"):
        op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON depolar TO app_rw")


def downgrade() -> None:
    op.drop_index("ix_fatura_satirlari_depo_id", table_name="fatura_satirlari")
    op.drop_constraint("fk_fatura_satirlari_depo_id", "fatura_satirlari", type_="foreignkey")
    op.drop_column("fatura_satirlari", "depo_id")

    op.drop_index("ix_stok_hareketleri_depo_id", table_name="stok_hareketleri")
    op.drop_constraint("fk_stok_hareketleri_depo_id", "stok_hareketleri", type_="foreignkey")
    op.drop_column("stok_hareketleri", "depo_id")

    for stmt in disable_rls_sql("depolar"):
        op.execute(stmt)
    op.drop_index("uq_depolar_tenant_varsayilan", table_name="depolar")
    op.drop_table("depolar")
