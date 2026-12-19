"""maliyet: hareketli agirlikli ortalama stok maliyeti defteri (append-only, RLS)

Revision ID: 0027_maliyet
Revises: 0024_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0027_maliyet"
down_revision = "0024_merge"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "stok_maliyet_hareketleri"


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("seq", sa.BigInteger(), sa.Identity(), nullable=False, unique=True),
        sa.Column("urun_id", UUID, sa.ForeignKey("urunler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("satir_id", UUID, sa.ForeignKey("fatura_satirlari.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tip", sa.String(8), nullable=False),
        sa.Column("kaynak_tip", sa.String(16), nullable=False),
        sa.Column("kaynak_id", UUID, nullable=False),
        sa.Column("miktar", sa.Numeric(19, 4), nullable=False),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("maliyetsiz_miktar", sa.Numeric(19, 4), nullable=False, server_default="0"),
        sa.Column("miktar_sonra", sa.Numeric(19, 4), nullable=False),
        sa.Column("deger_sonra", sa.Numeric(19, 4), nullable=False),
        sa.CheckConstraint("tip IN ('giris','cikis')", name="ck_stok_maliyet_hareketleri_tip"),
        sa.CheckConstraint(
            "kaynak_tip IN ('fatura','fatura_iptal')", name="ck_stok_maliyet_hareketleri_kaynak_tip"
        ),
        sa.CheckConstraint("miktar > 0 AND tutar >= 0", name="ck_stok_maliyet_hareketleri_tutar"),
        sa.CheckConstraint(
            "maliyetsiz_miktar >= 0 AND maliyetsiz_miktar <= miktar",
            name="ck_stok_maliyet_hareketleri_maliyetsiz",
        ),
        sa.CheckConstraint(
            "miktar_sonra >= 0 AND deger_sonra >= 0", name="ck_stok_maliyet_hareketleri_sonra"
        ),
    )
    op.create_index("ix_stok_maliyet_hareketleri_tenant_id", TABLO, ["tenant_id"])
    op.create_index("ix_stok_maliyet_hareketleri_urun_id", TABLO, ["urun_id"])
    op.create_index("ix_stok_maliyet_hareketleri_satir_id", TABLO, ["satir_id"])
    op.create_index("ix_stok_maliyet_hareketleri_kaynak_id", TABLO, ["kaynak_id"])
    op.create_index("ix_stok_maliyet_hareketleri_urun_seq", TABLO, ["tenant_id", "urun_id", "seq"])

    for stmt in enable_rls_sql(TABLO):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {TABLO} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {TABLO} TO app_rw")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {TABLO}_seq_seq TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(TABLO):
        op.execute(stmt)
    op.drop_index("ix_stok_maliyet_hareketleri_urun_seq", table_name=TABLO)
    op.drop_index("ix_stok_maliyet_hareketleri_kaynak_id", table_name=TABLO)
    op.drop_index("ix_stok_maliyet_hareketleri_satir_id", table_name=TABLO)
    op.drop_index("ix_stok_maliyet_hareketleri_urun_id", table_name=TABLO)
    op.drop_index("ix_stok_maliyet_hareketleri_tenant_id", table_name=TABLO)
    op.drop_table(TABLO)
