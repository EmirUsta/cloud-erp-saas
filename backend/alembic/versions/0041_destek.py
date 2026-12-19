"""destek talepleri ve mesajlari, RLS

Revision ID: 0041_destek
Revises: 0039_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import disable_rls_sql, enable_rls_sql

revision = "0041_destek"
down_revision = "0039_merge"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TALEP = "destek_talepleri"
MESAJ = "destek_mesajlari"


def _tenant_kolonu() -> sa.Column:
    return sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        TALEP,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("olusturan_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("konu", sa.String(150), nullable=False),
        sa.Column("kategori", sa.String(16), nullable=False),
        sa.Column("oncelik", sa.String(8), nullable=False, server_default="normal"),
        sa.Column("durum", sa.String(12), nullable=False, server_default="acik"),
        sa.Column("sayfa_yolu", sa.String(512), nullable=False, server_default=""),
        sa.Column("tarayici", sa.String(255), nullable=False, server_default=""),
        sa.Column(
            "guncelleme_zamani", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "kategori IN ('fatura','e_belge','muhasebe','hesap','diger')", name="ck_destek_talepleri_kategori"
        ),
        sa.CheckConstraint("oncelik IN ('normal','acil')", name="ck_destek_talepleri_oncelik"),
        sa.CheckConstraint("durum IN ('acik','yanitlandi','kapali')", name="ck_destek_talepleri_durum"),
    )
    op.create_index("ix_destek_talepleri_tenant_id", TALEP, ["tenant_id"])
    op.create_index("ix_destek_talepleri_olusturan_user_id", TALEP, ["olusturan_user_id"])

    op.create_table(
        MESAJ,
        sa.Column("id", UUID, primary_key=True),
        _tenant_kolonu(),
        sa.Column("talep_id", UUID, sa.ForeignKey("destek_talepleri.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gonderen_tur", sa.String(10), nullable=False),
        sa.Column("gonderen_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("metin", sa.Text, nullable=False),
        sa.Column("zaman", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("gonderen_tur IN ('kullanici','destek')", name="ck_destek_mesajlari_gonderen"),
        sa.CheckConstraint("char_length(metin) BETWEEN 1 AND 4000", name="ck_destek_mesajlari_metin"),
    )
    op.create_index("ix_destek_mesajlari_tenant_id", MESAJ, ["tenant_id"])
    op.create_index("ix_destek_mesajlari_talep_id", MESAJ, ["talep_id"])

    for tablo in (TALEP, MESAJ):
        for stmt in enable_rls_sql(tablo):
            op.execute(stmt)
    op.execute(f"REVOKE ALL ON {TALEP}, {MESAJ} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON {TALEP} TO app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {MESAJ} TO app_rw")


def downgrade() -> None:
    for tablo in (MESAJ, TALEP):
        for stmt in disable_rls_sql(tablo):
            op.execute(stmt)
    op.drop_index("ix_destek_mesajlari_talep_id", table_name=MESAJ)
    op.drop_index("ix_destek_mesajlari_tenant_id", table_name=MESAJ)
    op.drop_table(MESAJ)
    op.drop_index("ix_destek_talepleri_olusturan_user_id", table_name=TALEP)
    op.drop_index("ix_destek_talepleri_tenant_id", table_name=TALEP)
    op.drop_table(TALEP)
