"""cek/senet: portfoy kayitlari ve append-only hareket gecmisi, RLS

Revision ID: 0015_cek
Revises: 0014_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0015_cek"
down_revision = "0014_merge"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)

GRANTS = {
    "cek_senetler": "SELECT, INSERT, UPDATE",
    "cek_hareketleri": "SELECT, INSERT",
}


def _tenant_cols() -> list[sa.Column]:
    return [
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "cek_senetler",
        *_tenant_cols(),
        sa.Column("tur", sa.String(16), nullable=False),
        sa.Column("no", sa.String(64), nullable=False),
        sa.Column("banka_adi", sa.String(255)),
        sa.Column("sube", sa.String(255)),
        sa.Column("hesap_no", sa.String(64)),
        sa.Column("kesideci", sa.String(255)),
        sa.Column("duzenleyen", sa.String(255)),
        sa.Column("vade", sa.Date, nullable=False),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column("para_birimi", sa.String(3), nullable=False, server_default="TRY"),
        sa.Column("cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("durum", sa.String(16), nullable=False, server_default="portfoy"),
        sa.UniqueConstraint(
            "tenant_id",
            "tur",
            "no",
            "banka_adi",
            name="uq_cek_senetler_tenant_tur_no_banka",
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint(
            "tur IN ('alinan_cek','verilen_cek','alacak_senedi','borc_senedi')",
            name="ck_cek_senetler_tur",
        ),
        sa.CheckConstraint(
            "durum IN ('portfoy','tahsilde','tahsil_edildi','ciro_edildi','karsiliksiz','odendi','iptal')",
            name="ck_cek_senetler_durum",
        ),
        sa.CheckConstraint("tutar > 0", name="ck_cek_senetler_tutar"),
        sa.CheckConstraint("para_birimi = 'TRY'", name="ck_cek_senetler_para_birimi"),
    )
    op.create_index("ix_cek_senetler_tenant_id", "cek_senetler", ["tenant_id"])
    op.create_index("ix_cek_senetler_vade", "cek_senetler", ["vade"])
    op.create_index("ix_cek_senetler_cari_id", "cek_senetler", ["cari_id"])

    op.create_table(
        "cek_hareketleri",
        *_tenant_cols(),
        sa.Column("cek_id", UUID, sa.ForeignKey("cek_senetler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("eski_durum", sa.String(16)),
        sa.Column("yeni_durum", sa.String(16), nullable=False),
        sa.Column("tarih", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("aciklama", sa.Text, nullable=False),
        sa.Column("ilgili_cari_id", UUID, sa.ForeignKey("cariler.id", ondelete="RESTRICT")),
        sa.Column("kasa_hareket_id", UUID, sa.ForeignKey("kasa_hareketler.id", ondelete="RESTRICT")),
    )
    op.create_index("ix_cek_hareketleri_tenant_id", "cek_hareketleri", ["tenant_id"])
    op.create_index("ix_cek_hareketleri_cek_id", "cek_hareketleri", ["cek_id"])
    op.create_index("ix_cek_hareketleri_ilgili_cari_id", "cek_hareketleri", ["ilgili_cari_id"])
    op.create_index("ix_cek_hareketleri_kasa_hareket_id", "cek_hareketleri", ["kasa_hareket_id"])

    for table, grant in GRANTS.items():
        for stmt in enable_rls_sql(table):
            op.execute(stmt)
        op.execute(f"REVOKE ALL ON {table} FROM app_rw")
        op.execute(f"GRANT {grant} ON {table} TO app_rw")


def downgrade() -> None:
    for table in ("cek_hareketleri", "cek_senetler"):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
