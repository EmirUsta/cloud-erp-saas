"""kur farki: yevmiye kaynak_tip kur_farki ve kur_farki_kayitlari tablosu

Revision ID: 0040_kur_farki
Revises: 0039_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0040_kur_farki"
down_revision = "0039_merge"
branch_labels = None
depends_on = None

ESKI = "kaynak_tip IN ('fatura','tahsilat','odeme','manuel','acilis','iptal','cek')"
YENI = "kaynak_tip IN ('fatura','tahsilat','odeme','manuel','acilis','iptal','cek','kur_farki')"
TABLE = "kur_farki_kayitlari"


def upgrade() -> None:
    op.drop_constraint("ck_yevmiye_fisleri_kaynak_tip", "yevmiye_fisleri", type_="check")
    op.alter_column("yevmiye_fisleri", "kaynak_tip", type_=sa.String(16), existing_type=sa.String(8))
    op.create_check_constraint("ck_yevmiye_fisleri_kaynak_tip", "yevmiye_fisleri", YENI)

    op.create_table(
        TABLE,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tur", sa.String(16), nullable=False),
        sa.Column("tarih", sa.Date, nullable=False),
        sa.Column("cari_id", UUID(as_uuid=True), sa.ForeignKey("cariler.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("para_birimi", sa.String(3), nullable=False),
        sa.Column("hesap_kod", sa.String(10), nullable=False),
        sa.Column("tutar", sa.Numeric(19, 4), nullable=False),
        sa.Column(
            "fis_id",
            UUID(as_uuid=True),
            sa.ForeignKey("yevmiye_fisleri.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.UniqueConstraint("tenant_id", "tur", "tarih", "cari_id", "para_birimi", name="uq_kur_farki_kayitlari"),
        sa.CheckConstraint("tur IN ('degerleme','gerceklesen')", name="ck_kur_farki_kayitlari_tur"),
        sa.CheckConstraint("hesap_kod IN ('120','320')", name="ck_kur_farki_kayitlari_hesap"),
        sa.CheckConstraint("para_birimi ~ '^[A-Z]{3}$'", name="ck_kur_farki_kayitlari_para_birimi"),
    )
    op.create_index("ix_kur_farki_kayitlari_tenant_id", TABLE, ["tenant_id"])
    op.create_index("ix_kur_farki_kayitlari_tarih", TABLE, ["tarih"])
    op.create_index("ix_kur_farki_kayitlari_cari_id", TABLE, ["cari_id"])
    op.create_index("ix_kur_farki_kayitlari_fis_id", TABLE, ["fis_id"])

    for stmt in enable_rls_sql(TABLE):
        op.execute(stmt)
    op.execute(f"REVOKE ALL ON {TABLE} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {TABLE} TO app_rw")


def downgrade() -> None:
    for stmt in disable_rls_sql(TABLE):
        op.execute(stmt)
    op.drop_table(TABLE)
    op.execute("UPDATE yevmiye_fisleri SET kaynak_tip = 'manuel' WHERE kaynak_tip = 'kur_farki'")
    op.drop_constraint("ck_yevmiye_fisleri_kaynak_tip", "yevmiye_fisleri", type_="check")
    op.alter_column("yevmiye_fisleri", "kaynak_tip", type_=sa.String(8), existing_type=sa.String(16))
    op.create_check_constraint("ck_yevmiye_fisleri_kaynak_tip", "yevmiye_fisleri", ESKI)
