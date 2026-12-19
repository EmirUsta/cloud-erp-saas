"""firma kullanici oturumlari (refresh rotasyonu) ve kayitta e-posta kontrolu

Oturumlar tenant bagli satirlardir; refresh/logout istekleri tenant bilinmeden
geldigi icin token hash'i islem-yerel GUC (app.oturum_token_hash) ile acilir.
kayitli_eposta_var fonksiyonu kayit akisinda tenant baglami olmadan kullanici
e-postasinin varligini sorgular.

Revision ID: 0052_oturumlar
Revises: 0051_performans_rls
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import TENANT_EXPR, disable_rls_sql

revision = "0052_oturumlar"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None

TABLE = "oturumlar"
POLICY = "tenant_isolation"
OTURUM_HASH = "NULLIF(current_setting('app.oturum_token_hash', true), '')"
MUSAVIR_ID = "NULLIF(current_setting('app.musavir_id', true), '')::uuid"

USING = (
    f"token_hash = {OTURUM_HASH} "
    f"OR tenant_id = {TENANT_EXPR} "
    f"OR (sahip_tur = 'musavir' AND sahip_id = {MUSAVIR_ID})"
)
CHECK = (
    f"tenant_id = {TENANT_EXPR} "
    f"OR (sahip_tur = 'musavir' AND sahip_id = {MUSAVIR_ID})"
)

KAYITLI_EPOSTA_FN = """
CREATE OR REPLACE FUNCTION kayitli_eposta_var(p_email text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT EXISTS (SELECT 1 FROM users WHERE email = lower(p_email))
$$
"""


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sahip_tur", sa.String(12), nullable=False),
        sa.Column("sahip_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("aile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("olusturma", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("son_kullanim", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bitis", sa.DateTime(timezone=True), nullable=False),
        sa.Column("iptal_zamani", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(512), nullable=True),
        sa.CheckConstraint("sahip_tur IN ('kullanici','musavir')", name="ck_oturumlar_sahip_tur"),
        sa.UniqueConstraint("token_hash", name="uq_oturumlar_token_hash"),
    )
    op.create_index("ix_oturumlar_aile", TABLE, ["aile_id"])
    op.create_index("ix_oturumlar_sahip", TABLE, ["sahip_tur", "sahip_id"])
    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {TABLE}")
    op.execute(f"CREATE POLICY {POLICY} ON {TABLE} USING ({USING}) WITH CHECK ({CHECK})")
    op.execute(KAYITLI_EPOSTA_FN)
    op.execute("REVOKE ALL ON FUNCTION kayitli_eposta_var(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION kayitli_eposta_var(text) TO app_rw")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS kayitli_eposta_var(text)")
    for stmt in disable_rls_sql(TABLE):
        op.execute(stmt)
    op.drop_index("ix_oturumlar_sahip", table_name=TABLE)
    op.drop_index("ix_oturumlar_aile", table_name=TABLE)
    op.drop_table(TABLE)
